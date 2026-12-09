from rest_framework import serializers

from .models import Comprobante
from .qr import qr_data_uri


class ComprobanteSerializer(serializers.ModelSerializer):
    codigo = serializers.CharField(read_only=True)
    cliente = serializers.CharField(source="venta.cliente.razon_social", read_only=True)
    total = serializers.DecimalField(source="venta.total", max_digits=12, decimal_places=2, read_only=True)
    qr = serializers.SerializerMethodField()
    tipo_nombre = serializers.CharField(source="get_tipo_display", read_only=True)
    estado_nombre = serializers.CharField(source="get_estado_display", read_only=True)
    ver = serializers.SerializerMethodField()

    class Meta:
        model = Comprobante
        fields = ["id", "venta", "codigo", "tipo", "serie", "numero", "fecha", "cliente", "total", "proveedor",
                  "estado", "estado_nombre", "tipo_nombre", "aceptada_por_sunat", "sunat_codigo", "sunat_descripcion", "sunat_observaciones", "hash",
                  "enlace", "ver", "enlace_pdf",
                  "enlace_xml", "enlace_cdr", "cadena_qr", "qr", "intentos", "monto_letras"]

    def get_qr(self, obj):
        """QR incrustado como data URI: no depende de una segunda petición."""
        return qr_data_uri(obj.cadena_qr)

    def get_ver(self, obj):
        return f"/comprobantes/{obj.pk}/"
