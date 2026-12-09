from django.http import HttpResponse
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from usuarios.permissions import ADMIN, CAJERO, roles

from . import services
from .http import ServicioNoDisponible
from .models import Comprobante
from .qr import qr_svg
from .serializers import ComprobanteSerializer


class ComprobanteViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = ComprobanteSerializer
    permission_classes = [roles(ADMIN)]
    filterset_fields = ["estado", "tipo"]

    def get_queryset(self):
        return Comprobante.objects.select_related("venta__cliente")

    def get_permissions(self):
        if self.action in ("retrieve", "qr", "list"):
            return [roles(ADMIN, CAJERO)()]
        return super().get_permissions()

    @action(detail=True, methods=["post"])
    def reenviar(self, request, pk=None):
        return self._ejecutar(services.reenviar)

    @action(detail=True, methods=["post"])
    def consultar(self, request, pk=None):
        return self._ejecutar(services.consultar_comprobante)

    def _ejecutar(self, funcion):
        try:
            c = funcion(self.get_object())
        except ServicioNoDisponible as exc:
            return Response({"detail": f"El proveedor no responde ({exc})."}, status=503)
        return Response(ComprobanteSerializer(c).data)

    @action(detail=True, methods=["get"])
    def qr(self, request, pk=None):
        c = self.get_object()
        return HttpResponse(qr_svg(c.cadena_qr or c.codigo), content_type="image/svg+xml")
