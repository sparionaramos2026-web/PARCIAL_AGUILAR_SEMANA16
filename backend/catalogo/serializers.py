from rest_framework import serializers

from .models import Categoria, Marca, Presentacion, Producto
from .services import advertencia_precio


class CategoriaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Categoria
        fields = ["id", "nombre"]


class MarcaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Marca
        fields = ["id", "nombre"]


class PresentacionSerializer(serializers.ModelSerializer):
    advertencia = serializers.SerializerMethodField()

    class Meta:
        model = Presentacion
        fields = ["id", "producto", "nombre", "factor", "precio_venta", "es_base", "es_compra", "codigo_barras",
                  "advertencia"]
        read_only_fields = ["producto"]

    def get_advertencia(self, obj):
        return advertencia_precio(obj)

    def validate(self, attrs):
        factor = attrs.get("factor", getattr(self.instance, "factor", None))
        if factor is not None and factor <= 0:
            raise serializers.ValidationError({"factor": "El factor debe ser mayor que 0."})
        if attrs.get("es_base", getattr(self.instance, "es_base", False)) and factor != 1:
            raise serializers.ValidationError({"factor": "La presentación base debe tener factor 1."})
        return attrs


class ProductoSerializer(serializers.ModelSerializer):
    presentaciones = PresentacionSerializer(many=True, read_only=True)
    categoria_nombre = serializers.CharField(source="categoria.nombre", read_only=True)
    marca_nombre = serializers.CharField(source="marca.nombre", read_only=True, default="")

    class Meta:
        model = Producto
        fields = ["id", "codigo", "nombre", "categoria", "categoria_nombre", "marca", "marca_nombre", "unidad_base",
                  "unidad_sunat", "tipo_afectacion_igv", "costo_promedio", "proveedor_preferido", "activo",
                  "presentaciones"]
        read_only_fields = ["costo_promedio"]
