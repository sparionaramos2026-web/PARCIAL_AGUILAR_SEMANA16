from django.contrib import admin

from .models import DetalleOrdenCompra, OrdenCompra, ProductoProveedor, Proveedor


class ProductoProveedorInline(admin.TabularInline):
    model = ProductoProveedor
    extra = 1
    autocomplete_fields = ("producto",)


@admin.register(Proveedor)
class ProveedorAdmin(admin.ModelAdmin):
    list_display = ("ruc", "razon_social", "contacto", "telefono", "email")
    search_fields = ("ruc", "razon_social")
    inlines = [ProductoProveedorInline]


class DetalleOCInline(admin.TabularInline):
    model = DetalleOrdenCompra
    extra = 0


@admin.register(OrdenCompra)
class OrdenCompraAdmin(admin.ModelAdmin):
    list_display = ("codigo", "fecha", "proveedor", "almacen", "estado", "total")
    list_filter = ("estado",)
    inlines = [DetalleOCInline]
