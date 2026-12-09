from django.db.models import F, Prefetch, Q
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from inventario.models import Almacen, StockAlmacen
from usuarios.permissions import ADMIN, ALMACENERO, CAJERO, roles

from .models import Categoria, Marca, Presentacion, Producto
from .serializers import CategoriaSerializer, MarcaSerializer, PresentacionSerializer, ProductoSerializer
from .services import stock_en_presentacion


class CategoriaViewSet(viewsets.ModelViewSet):
    queryset = Categoria.objects.all()
    serializer_class = CategoriaSerializer
    permission_classes = [roles(ADMIN)]


class MarcaViewSet(viewsets.ModelViewSet):
    queryset = Marca.objects.all()
    serializer_class = MarcaSerializer
    permission_classes = [roles(ADMIN)]


class ProductoViewSet(viewsets.ModelViewSet):
    serializer_class = ProductoSerializer
    permission_classes = [roles(ADMIN)]

    def get_queryset(self):
        qs = Producto.objects.select_related("categoria", "marca").prefetch_related("presentaciones")
        p = self.request.query_params
        if p.get("q"):
            qs = qs.filter(Q(codigo__icontains=p["q"]) | Q(nombre__icontains=p["q"]))
        if p.get("categoria"):
            qs = qs.filter(categoria_id=p["categoria"])
        if p.get("critico") == "true":
            qs = qs.filter(stocks__stock_minimo__gt=0, stocks__cantidad__lte=F("stocks__stock_minimo")).distinct()
        return qs

    def get_permissions(self):
        if self.action == "buscar":
            return [roles(ADMIN, CAJERO, ALMACENERO)()]
        return super().get_permissions()

    @extend_schema(parameters=[OpenApiParameter("q", str), OpenApiParameter("almacen", int)])
    @action(detail=False, methods=["get"])
    def buscar(self, request):
        """RF-10/RF-11: búsqueda del POS con presentaciones y stock por almacén (sin costos)."""
        q = request.query_params.get("q", "").strip()
        if len(q) < 2:
            return Response([])
        almacenes = list(Almacen.objects.filter(activo=True))
        productos = (Producto.objects.filter(activo=True)
                     .filter(Q(codigo__istartswith=q) | Q(nombre__icontains=q) | Q(presentaciones__codigo_barras=q))
                     .distinct()
                     .prefetch_related("presentaciones",
                                       Prefetch("stocks", queryset=StockAlmacen.objects.select_related("almacen")))
                     [:20])
        datos = []
        for prod in productos:
            stocks = {s.almacen_id: s for s in prod.stocks.all()}
            pres = list(prod.presentaciones.all())
            datos.append({
                "id": prod.id, "codigo": prod.codigo, "nombre": prod.nombre, "unidad_base": prod.unidad_base,
                "presentaciones": [{"id": p.id, "nombre": p.nombre, "factor": str(p.factor),
                                    "precio_venta": str(p.precio_venta), "es_base": p.es_base} for p in pres],
                "stock": [{
                    "almacen_id": a.id, "almacen": a.nombre,
                    "cantidad": str(stocks[a.id].cantidad if a.id in stocks else 0),
                    "stock_minimo": str(stocks[a.id].stock_minimo if a.id in stocks else 0),
                    "critico": stocks[a.id].es_critico if a.id in stocks else False,
                    "por_presentacion": {str(p.id): stock_en_presentacion(stocks[a.id].cantidad if a.id in stocks else 0, p)
                                         for p in pres},
                } for a in almacenes],
            })
        return Response(datos)

    @action(detail=True, methods=["get", "post", "put"])
    def presentaciones(self, request, pk=None):
        producto = self.get_object()
        if request.method == "GET":
            return Response(PresentacionSerializer(producto.presentaciones.all(), many=True).data)
        instancia = None
        if request.method == "PUT":
            instancia = producto.presentaciones.filter(pk=request.data.get("id")).first()
            if not instancia:
                return Response({"detail": "Indique el id de la presentación."}, status=400)
        s = PresentacionSerializer(instancia, data=request.data, partial=instancia is not None)
        s.is_valid(raise_exception=True)
        s.save(producto=producto)
        return Response(s.data, status=status.HTTP_201_CREATED if instancia is None else 200)
