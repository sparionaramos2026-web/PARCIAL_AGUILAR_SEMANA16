from decimal import Decimal

from rest_framework import serializers

from .models import Cliente, DetalleVenta, Venta


class ClienteSerializer(serializers.ModelSerializer):
    class Meta:
        model = Cliente
        fields = ["id", "tipo_documento", "numero_documento", "razon_social", "direccion", "email"]


class ItemVentaSerializer(serializers.Serializer):
    presentacion_id = serializers.IntegerField()
    cantidad = serializers.DecimalField(max_digits=12, decimal_places=4, min_value=Decimal("0.0001"))


class ClienteVentaSerializer(serializers.Serializer):
    tipo_documento = serializers.ChoiceField(choices=Cliente.TipoDoc.choices)
    numero_documento = serializers.CharField(max_length=15, required=False, allow_blank=True)
    razon_social = serializers.CharField(max_length=200, required=False, allow_blank=True)
    direccion = serializers.CharField(max_length=250, required=False, allow_blank=True)


class VentaCrearSerializer(serializers.Serializer):
    almacen_id = serializers.IntegerField()
    tipo_comprobante = serializers.ChoiceField(choices=[("01", "Factura"), ("03", "Boleta")])
    cliente = ClienteVentaSerializer()
    items = ItemVentaSerializer(many=True)


class DetalleVentaSerializer(serializers.ModelSerializer):
    producto_nombre = serializers.CharField(source="producto.nombre", read_only=True)
    presentacion_nombre = serializers.CharField(source="presentacion.nombre", read_only=True)

    class Meta:
        model = DetalleVenta
        fields = ["producto", "producto_nombre", "presentacion", "presentacion_nombre", "cantidad", "cantidad_base",
                  "precio_unitario", "valor_unitario", "igv", "subtotal", "total"]


class VentaSerializer(serializers.ModelSerializer):
    cliente = ClienteSerializer(read_only=True)
    almacen_nombre = serializers.CharField(source="almacen.nombre", read_only=True)
    detalles = DetalleVentaSerializer(many=True, read_only=True)
    comprobante = serializers.SerializerMethodField()

    class Meta:
        model = Venta
        fields = ["id", "fecha", "estado", "cliente", "almacen", "almacen_nombre", "op_gravada", "igv", "total",
                  "detalles", "comprobante"]

    def get_comprobante(self, obj):
        from facturacion.serializers import ComprobanteSerializer
        c = getattr(obj, "comprobante", None)
        return ComprobanteSerializer(c).data if c else None
