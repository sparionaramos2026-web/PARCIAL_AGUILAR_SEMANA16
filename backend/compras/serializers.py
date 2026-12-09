from rest_framework import serializers

from .models import DetalleOrdenCompra, OrdenCompra, ProductoProveedor, Proveedor


class ProductoProveedorSerializer(serializers.ModelSerializer):
    producto_nombre = serializers.CharField(source="producto.nombre", read_only=True)

    class Meta:
        model = ProductoProveedor
        fields = ["id", "producto", "producto_nombre", "presentacion_compra", "precio_compra", "dias_entrega"]


class ProveedorSerializer(serializers.ModelSerializer):
    productos = ProductoProveedorSerializer(many=True, read_only=True)

    class Meta:
        model = Proveedor
        fields = ["id", "ruc", "razon_social", "direccion", "contacto", "telefono", "email", "productos"]


class DetalleOrdenSerializer(serializers.ModelSerializer):
    producto_nombre = serializers.CharField(source="producto.nombre", read_only=True)
    presentacion_nombre = serializers.CharField(source="presentacion.nombre", read_only=True)

    class Meta:
        model = DetalleOrdenCompra
        fields = ["id", "producto", "producto_nombre", "presentacion", "presentacion_nombre", "cantidad",
                  "cantidad_base", "costo_unitario", "subtotal"]
        read_only_fields = ["cantidad_base", "subtotal"]


class OrdenCompraSerializer(serializers.ModelSerializer):
    proveedor_nombre = serializers.CharField(source="proveedor.razon_social", read_only=True)
    almacen_nombre = serializers.CharField(source="almacen.nombre", read_only=True)
    detalles = DetalleOrdenSerializer(many=True, read_only=True)

    class Meta:
        model = OrdenCompra
        fields = ["id", "codigo", "fecha", "proveedor", "proveedor_nombre", "almacen", "almacen_nombre", "estado",
                  "subtotal", "igv", "total", "observaciones", "detalles"]
        read_only_fields = ["codigo", "fecha", "estado", "subtotal", "igv", "total"]
