from decimal import Decimal

from rest_framework import serializers

from .models import AlertaStock, Almacen, MovimientoKardex, StockAlmacen


class AlmacenSerializer(serializers.ModelSerializer):
    class Meta:
        model = Almacen
        fields = ["id", "nombre", "direccion", "activo"]


class StockSerializer(serializers.ModelSerializer):
    producto_codigo = serializers.CharField(source="producto.codigo", read_only=True)
    producto_nombre = serializers.CharField(source="producto.nombre", read_only=True)
    almacen_nombre = serializers.CharField(source="almacen.nombre", read_only=True)
    critico = serializers.BooleanField(source="es_critico", read_only=True)

    class Meta:
        model = StockAlmacen
        fields = ["id", "producto", "producto_codigo", "producto_nombre", "almacen", "almacen_nombre", "cantidad",
                  "stock_minimo", "stock_maximo", "critico"]
        read_only_fields = ["producto", "almacen", "cantidad"]

    def validate(self, attrs):
        minimo = attrs.get("stock_minimo", self.instance.stock_minimo if self.instance else 0)
        maximo = attrs.get("stock_maximo", self.instance.stock_maximo if self.instance else 0)
        if minimo < 0:
            raise serializers.ValidationError({"stock_minimo": "El mínimo no puede ser negativo."})
        if maximo <= minimo:
            raise serializers.ValidationError({"stock_maximo": "El máximo debe ser mayor que el mínimo."})
        return attrs


class MovimientoSerializer(serializers.ModelSerializer):
    producto_nombre = serializers.CharField(source="producto.nombre", read_only=True)
    almacen_nombre = serializers.CharField(source="almacen.nombre", read_only=True)
    usuario_nombre = serializers.CharField(source="usuario.username", read_only=True, default="")
    tipo_nombre = serializers.CharField(source="get_tipo_display", read_only=True)

    class Meta:
        model = MovimientoKardex
        fields = ["id", "fecha", "producto", "producto_nombre", "almacen", "almacen_nombre", "usuario_nombre", "tipo",
                  "tipo_nombre", "cantidad", "costo_unitario", "costo_total", "saldo_cantidad", "saldo_costo_promedio",
                  "documento_tipo", "documento_id", "motivo"]


class AlertaSerializer(serializers.ModelSerializer):
    producto_nombre = serializers.CharField(source="producto.nombre", read_only=True)
    almacen_nombre = serializers.CharField(source="almacen.nombre", read_only=True)
    orden_codigo = serializers.CharField(source="orden_compra.codigo", read_only=True, default=None)

    class Meta:
        model = AlertaStock
        fields = ["id", "fecha", "producto", "producto_nombre", "almacen", "almacen_nombre", "stock_al_alertar",
                  "estado", "orden_compra", "orden_codigo"]


class TransferenciaSerializer(serializers.Serializer):
    producto = serializers.IntegerField()
    origen = serializers.IntegerField()
    destino = serializers.IntegerField()
    cantidad = serializers.DecimalField(max_digits=14, decimal_places=4, min_value=Decimal("0.0001"))
    motivo = serializers.CharField(required=False, allow_blank=True)


class AjusteSerializer(serializers.Serializer):
    producto = serializers.IntegerField()
    almacen = serializers.IntegerField()
    cantidad = serializers.DecimalField(max_digits=14, decimal_places=4, help_text="Positiva suma, negativa resta")
    motivo = serializers.CharField()
