from django.utils.dateparse import parse_date
from rest_framework.response import Response
from rest_framework.views import APIView

from usuarios.permissions import ADMIN, roles

from . import services


def _filtros(request):
    p = request.query_params
    return {"desde": parse_date(p.get("desde") or "") or None, "hasta": parse_date(p.get("hasta") or "") or None,
            "almacen": p.get("almacen") or None}


class ResumenView(APIView):
    permission_classes = [roles(ADMIN)]

    def get(self, request):
        f = _filtros(request)
        return Response({**services.resumen(**f), "ventas_por_dia": services.ventas_por_dia(**f),
                         "top_rotacion": services.top_rotacion(**f)})


class RentabilidadView(APIView):
    permission_classes = [roles(ADMIN)]

    def get(self, request):
        return Response(services.rentabilidad(**_filtros(request)))


class CriticosView(APIView):
    permission_classes = [roles(ADMIN)]

    def get(self, request):
        f = _filtros(request)
        return Response([{
            "producto_id": c["stock"].producto_id, "producto": c["stock"].producto.nombre,
            "almacen_id": c["stock"].almacen_id, "almacen": c["stock"].almacen.nombre,
            "stock": c["stock"].cantidad, "stock_minimo": c["stock"].stock_minimo,
            "stock_maximo": c["stock"].stock_maximo,
            "alerta_id": c["alerta"].id if c["alerta"] else None,
            "alerta_estado": c["alerta"].estado if c["alerta"] else None,
        } for c in services.criticos(f["almacen"])])
