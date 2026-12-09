from django.contrib import admin, messages

from inventario.models import StockAlmacen

from .models import Categoria, Marca, Presentacion, Producto
from .services import advertencia_precio


class PresentacionInline(admin.TabularInline):
    model = Presentacion
    extra = 1


class StockInline(admin.TabularInline):
    model = StockAlmacen
    extra = 0
    fields = ("almacen", "cantidad", "stock_minimo", "stock_maximo")
    readonly_fields = ("cantidad",)  # el stock solo cambia por movimientos de kardex


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = ("codigo", "nombre", "categoria", "marca", "unidad_base", "costo_promedio", "proveedor_preferido", "activo")
    list_filter = ("categoria", "marca", "activo")
    search_fields = ("codigo", "nombre")
    readonly_fields = ("costo_promedio",)
    inlines = [PresentacionInline, StockInline]

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        producto = form.instance
        if not producto.presentaciones.filter(es_base=True).exists():
            messages.error(request, "Falta la presentación base (factor 1). El POS no podrá vender este producto.")
        for p in producto.presentaciones.all():
            if aviso := advertencia_precio(p):
                messages.warning(request, aviso)


admin.site.register(Categoria)
admin.site.register(Marca)
