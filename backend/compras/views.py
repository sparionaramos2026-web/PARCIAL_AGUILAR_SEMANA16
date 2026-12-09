from django.db import transaction
from django.http import HttpResponse
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from usuarios.permissions import ADMIN, ALMACENERO, roles

from . import services
from .models import OrdenCompra, Proveedor
from .pdf import orden_pdf
from .serializers import OrdenCompraSerializer, ProveedorSerializer


class ProveedorViewSet(viewsets.ModelViewSet):
    queryset = Proveedor.objects.prefetch_related("productos__producto")
    serializer_class = ProveedorSerializer
    permission_classes = [roles(ADMIN)]


class OrdenCompraViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                         mixins.UpdateModelMixin, viewsets.GenericViewSet):
    serializer_class = OrdenCompraSerializer
    permission_classes = [roles(ADMIN, ALMACENERO)]
    filterset_fields = ["estado", "proveedor", "almacen"]
    permisos_por_accion = {"enviar": (ADMIN,), "pdf": (ADMIN, ALMACENERO), "recibir": (ADMIN, ALMACENERO)}

    def get_queryset(self):
        return OrdenCompra.objects.select_related("proveedor", "almacen").prefetch_related(
            "detalles__producto", "detalles__presentacion")

    def get_permissions(self):
        if self.action in self.permisos_por_accion:
            return [roles(*self.permisos_por_accion[self.action])()]
        return super().get_permissions()

    @transaction.atomic
    def perform_create(self, serializer):
        serializer.save(codigo=services.siguiente_codigo(), usuario=self.request.user)

    def perform_update(self, serializer):
        if serializer.instance.estado != OrdenCompra.Estado.BORRADOR:
            from rest_framework.exceptions import ValidationError
            raise ValidationError("Solo se edita una orden en borrador.")
        serializer.save()

    def _transicion(self, funcion, *args):
        try:
            orden = funcion(self.get_object(), *args)
        except services.OrdenInvalida as exc:
            return Response({"detail": str(exc)}, status=400)
        return Response(OrdenCompraSerializer(self.get_queryset().get(pk=orden.pk)).data)

    @action(detail=True, methods=["post"])
    def enviar(self, request, pk=None):
        return self._transicion(services.enviar)

    @action(detail=True, methods=["post"])
    def recibir(self, request, pk=None):
        return self._transicion(services.recibir_orden, request.user)

    @action(detail=True, methods=["post"])
    def anular(self, request, pk=None):
        return self._transicion(services.anular)

    @action(detail=True, methods=["get"])
    def pdf(self, request, pk=None):
        orden = self.get_object()
        resp = HttpResponse(orden_pdf(orden), content_type="application/pdf")
        resp["Content-Disposition"] = f'inline; filename="{orden.codigo}.pdf"'
        return resp
