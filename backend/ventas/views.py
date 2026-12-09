from django.db import transaction
from django.shortcuts import get_object_or_404
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from catalogo.models import Presentacion
from facturacion import consultas
from facturacion.serializers import ComprobanteSerializer
from facturacion.services import anular, emitir_comprobante
from inventario.models import Almacen, StockAlmacen
from inventario.services import StockInsuficiente, cantidad_sugerida
from usuarios.permissions import ADMIN, CAJERO, roles

from . import services
from .models import Cliente, Venta
from .serializers import ClienteSerializer, VentaCrearSerializer, VentaSerializer


class ClienteViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    queryset = Cliente.objects.all().order_by("razon_social")
    serializer_class = ClienteSerializer
    permission_classes = [roles(ADMIN, CAJERO)]
    filterset_fields = ["tipo_documento", "numero_documento"]


class ConsultaDocumentoView(APIView):
    """Proxy a Factiliza. Primero busca en la tabla Cliente para no consultar dos veces."""
    permission_classes = [roles(ADMIN, CAJERO)]
    tipo = None

    def get(self, request, numero):
        guardado = Cliente.objects.filter(tipo_documento=self.tipo, numero_documento=numero).first()
        if guardado:
            return Response({**ClienteSerializer(guardado).data, "fuente": "base de datos"})
        try:
            datos = consultas.consultar_dni(numero) if self.tipo == "1" else consultas.consultar_ruc(numero)
        except consultas.ConsultaInvalida as exc:
            return Response({"detail": str(exc)}, status=400)
        except consultas.ServicioNoDisponible:
            return Response({"detail": "Factiliza no responde. Escriba los datos a mano."}, status=503)
        if datos["razon_social"]:
            Cliente.objects.update_or_create(
                tipo_documento=self.tipo, numero_documento=datos["numero_documento"],
                defaults={"razon_social": datos["razon_social"], "direccion": datos["direccion"]})
        return Response({**datos, "fuente": "factiliza"})


class VentaViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = VentaSerializer
    permission_classes = [roles(ADMIN, CAJERO)]
    filterset_fields = ["almacen", "estado"]

    def get_queryset(self):
        return Venta.objects.select_related("cliente", "almacen", "comprobante").prefetch_related(
            "detalles__producto", "detalles__presentacion")

    def create(self, request):
        s = VentaCrearSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        almacen = get_object_or_404(Almacen, pk=d["almacen_id"], activo=True)
        presentaciones = Presentacion.objects.select_related("producto").in_bulk([i["presentacion_id"] for i in d["items"]])
        try:
            lineas = [services.Linea(presentaciones[i["presentacion_id"]], i["cantidad"]) for i in d["items"]]
        except KeyError:
            return Response({"detail": "Una de las presentaciones no existe."}, status=400)
        try:
            cliente = self._cliente(d["cliente"])
            venta, comprobante, alertas = services.registrar_venta(
                almacen, cliente, lineas, request.user, d["tipo_comprobante"])
        except StockInsuficiente as exc:
            return Response({"detail": f"Stock insuficiente en {exc.almacen.nombre} para {exc.producto.nombre} "
                                       f"(disponible: {exc.disponible.normalize():f} {exc.producto.unidad_base})."},
                            status=409)
        except services.VentaInvalida as exc:
            return Response({"detail": str(exc)}, status=400)
        # Ya hay commit: la emisión puede fallar sin afectar la venta (RNF-05).
        comprobante = emitir_comprobante(comprobante.pk)
        return Response({
            "venta_id": venta.id,
            "total": f"{venta.total:.2f}",
            "op_gravada": f"{venta.op_gravada:.2f}",
            "igv": f"{venta.igv:.2f}",
            "comprobante": ComprobanteSerializer(comprobante).data,
            "alertas": [self._alerta(a) for a in alertas],
        }, status=status.HTTP_201_CREATED)

    @staticmethod
    def _cliente(datos):
        tipo = datos["tipo_documento"]
        if tipo == Cliente.TipoDoc.VARIOS:
            return services.cliente_varios()
        numero = (datos.get("numero_documento") or "").strip()
        if not numero or not datos.get("razon_social", "").strip() and not Cliente.objects.filter(
                tipo_documento=tipo, numero_documento=numero).exists():
            raise services.VentaInvalida("Indique el documento y el nombre o razón social del cliente.")
        defaults = {k: datos[k].strip() for k in ("razon_social", "direccion") if datos.get(k, "").strip()}
        cliente, _ = Cliente.objects.update_or_create(tipo_documento=tipo, numero_documento=numero, defaults=defaults)
        return cliente

    @staticmethod
    def _alerta(a):
        stock = StockAlmacen.objects.select_related("producto").get(producto_id=a.producto_id, almacen_id=a.almacen_id)
        presentacion, sugerida = cantidad_sugerida(stock)
        return {"id": a.id, "producto": a.producto.nombre, "almacen": a.almacen.nombre,
                "stock_actual": f"{stock.cantidad.normalize():f}", "stock_minimo": f"{stock.stock_minimo.normalize():f}",
                "cantidad_sugerida": f"{sugerida.normalize():f}", "presentacion_compra": presentacion.nombre}

    @action(detail=True, methods=["post"], permission_classes=[roles(ADMIN)])
    def anular(self, request, pk=None):
        venta = self.get_object()
        motivo = request.data.get("motivo", "").strip()
        if not motivo:
            return Response({"detail": "Indique el motivo de la anulación."}, status=400)
        try:
            with transaction.atomic():
                if hasattr(venta, "comprobante"):
                    anular(venta.comprobante, motivo, request.user)
                else:
                    services.anular_venta(venta, request.user, motivo)
        except (ValueError, services.VentaInvalida) as exc:
            return Response({"detail": str(exc)}, status=400)
        venta.refresh_from_db()
        return Response(VentaSerializer(venta).data)
