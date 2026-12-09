import csv

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from catalogo.models import Producto
from compras.services import OrdenInvalida, generar_oc_desde_alerta
from usuarios.permissions import ADMIN, ALMACENERO, CAJERO, roles

from . import services
from .models import AlertaStock, Almacen, MovimientoKardex, StockAlmacen
from .serializers import (AjusteSerializer, AlertaSerializer, AlmacenSerializer, MovimientoSerializer,
                          StockSerializer, TransferenciaSerializer)


class AlmacenViewSet(viewsets.ModelViewSet):
    queryset = Almacen.objects.all()
    serializer_class = AlmacenSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [roles(ADMIN, CAJERO, ALMACENERO)()]
        return [roles(ADMIN)()]


class StockViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet):
    serializer_class = StockSerializer
    permission_classes = [roles(ADMIN, ALMACENERO)]
    filterset_fields = ["almacen", "producto"]

    def get_queryset(self):
        return StockAlmacen.objects.select_related("producto", "almacen").order_by("producto__nombre", "almacen_id")


def _error(msg, code=status.HTTP_400_BAD_REQUEST):
    return Response({"detail": msg}, status=code)


class TransferenciaView(APIView):
    permission_classes = [roles(ADMIN, ALMACENERO)]

    def post(self, request):
        s = TransferenciaSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        try:
            stock = services.transferir(get_object_or_404(Producto, pk=d["producto"]),
                                        get_object_or_404(Almacen, pk=d["origen"]),
                                        get_object_or_404(Almacen, pk=d["destino"]),
                                        d["cantidad"], request.user, d.get("motivo", ""))
        except (services.StockInsuficiente, ValueError) as exc:
            return _error(str(exc))
        return Response(StockSerializer(stock).data, status=201)


class AjusteView(APIView):
    permission_classes = [roles(ADMIN, ALMACENERO)]

    def post(self, request):
        s = AjusteSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        d = s.validated_data
        try:
            stock = services.ajustar(get_object_or_404(Producto, pk=d["producto"]),
                                     get_object_or_404(Almacen, pk=d["almacen"]), d["cantidad"], d["motivo"],
                                     request.user)
        except (services.StockInsuficiente, ValueError) as exc:
            return _error(str(exc))
        return Response(StockSerializer(stock).data, status=201)


def kardex_queryset(params):
    qs = MovimientoKardex.objects.select_related("producto", "almacen", "usuario")
    if params.get("producto"):
        qs = qs.filter(producto_id=params["producto"])
    if params.get("almacen"):
        qs = qs.filter(almacen_id=params["almacen"])
    if params.get("desde"):
        qs = qs.filter(fecha__date__gte=params["desde"])
    if params.get("hasta"):
        qs = qs.filter(fecha__date__lte=params["hasta"])
    return qs


class KardexViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = MovimientoSerializer
    permission_classes = [roles(ADMIN, ALMACENERO)]

    def get_queryset(self):
        return kardex_queryset(self.request.query_params)

    @action(detail=False, methods=["get"], permission_classes=[roles(ADMIN, ALMACENERO)])
    def exportar(self, request):
        return kardex_csv(self.get_queryset())


def kardex_csv(qs):
    """RF-24: CSV con separador ; y BOM para que Excel lo abra con tildes."""
    resp = HttpResponse(content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = 'attachment; filename="kardex.csv"'
    resp.write("\ufeff")
    w = csv.writer(resp, delimiter=";")
    w.writerow(["Fecha", "Producto", "Almacén", "Tipo", "Entrada", "Salida", "Costo unit.", "Costo total",
                "Saldo", "Costo promedio", "Documento", "Usuario", "Motivo"])
    for m in qs:
        w.writerow([timezone.localtime(m.fecha).strftime("%d/%m/%Y %H:%M"), m.producto.nombre, m.almacen.nombre,
                    m.get_tipo_display(), m.cantidad if m.es_entrada else "", "" if m.es_entrada else m.cantidad,
                    m.costo_unitario, m.costo_total, m.saldo_cantidad, m.saldo_costo_promedio,
                    f"{m.documento_tipo} {m.documento_id}".strip(), m.usuario.username if m.usuario else "", m.motivo])
    return resp


class AlertaViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = AlertaSerializer
    permission_classes = [roles(ADMIN, ALMACENERO)]
    filterset_fields = ["estado", "almacen", "producto"]

    def get_queryset(self):
        return AlertaStock.objects.select_related("producto", "almacen", "orden_compra")

    def get_permissions(self):
        # RNF-12: el cajero genera la OC desde el aviso del POS.
        if self.action == "generar_oc":
            return [roles(ADMIN, ALMACENERO, CAJERO)()]
        return super().get_permissions()

    @action(detail=True, methods=["post"], url_path="generar-oc")
    def generar_oc(self, request, pk=None):
        try:
            orden = generar_oc_desde_alerta(self.get_object(), request.user)
        except OrdenInvalida as exc:
            return _error(str(exc))
        return Response({"orden_id": orden.id, "codigo": orden.codigo,
                         "pdf": f"/api/v1/ordenes-compra/{orden.id}/pdf/"}, status=201)
