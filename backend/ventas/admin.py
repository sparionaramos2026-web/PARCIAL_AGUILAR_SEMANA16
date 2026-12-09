from django.contrib import admin

from .models import Cliente, DetalleVenta, Venta


class DetalleInline(admin.TabularInline):
    model = DetalleVenta
    extra = 0
    can_delete = False

    def has_change_permission(self, request, obj=None):
        return False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Venta)
class VentaAdmin(admin.ModelAdmin):
    list_display = ("id", "fecha", "cliente", "almacen", "total", "margen", "estado", "usuario")
    list_filter = ("estado", "almacen")
    inlines = [DetalleInline]

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(Cliente)
class ClienteAdmin(admin.ModelAdmin):
    list_display = ("tipo_documento", "numero_documento", "razon_social", "direccion")
    search_fields = ("numero_documento", "razon_social")
