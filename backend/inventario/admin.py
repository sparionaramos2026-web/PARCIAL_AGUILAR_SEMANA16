from django.contrib import admin

from .models import AlertaStock, Almacen, MovimientoKardex, StockAlmacen


@admin.register(Almacen)
class AlmacenAdmin(admin.ModelAdmin):
    list_display = ("nombre", "direccion", "activo")


@admin.register(StockAlmacen)
class StockAdmin(admin.ModelAdmin):
    list_display = ("producto", "almacen", "cantidad", "stock_minimo", "stock_maximo")
    list_filter = ("almacen",)
    search_fields = ("producto__nombre", "producto__codigo")
    readonly_fields = ("cantidad",)


@admin.register(MovimientoKardex)
class KardexAdmin(admin.ModelAdmin):
    list_display = ("fecha", "producto", "almacen", "tipo", "cantidad", "costo_unitario", "saldo_cantidad", "usuario")
    list_filter = ("tipo", "almacen")
    search_fields = ("producto__nombre",)

    def has_change_permission(self, request, obj=None):
        return False

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AlertaStock)
class AlertaAdmin(admin.ModelAdmin):
    list_display = ("fecha", "producto", "almacen", "stock_al_alertar", "estado", "orden_compra")
    list_filter = ("estado", "almacen")
