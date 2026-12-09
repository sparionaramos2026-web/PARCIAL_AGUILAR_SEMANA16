from django.contrib import admin

from .models import Comprobante, LogIntegracion, Serie


@admin.register(Serie)
class SerieAdmin(admin.ModelAdmin):
    list_display = ("serie", "tipo_comprobante", "correlativo_actual")


@admin.register(Comprobante)
class ComprobanteAdmin(admin.ModelAdmin):
    list_display = ("codigo", "fecha", "proveedor", "estado", "aceptada_por_sunat", "intentos")
    list_filter = ("estado", "tipo", "proveedor")
    readonly_fields = [f.name for f in Comprobante._meta.fields]


@admin.register(LogIntegracion)
class LogAdmin(admin.ModelAdmin):
    list_display = ("fecha", "servicio", "operacion", "http_status", "duracion_ms", "comprobante")
    list_filter = ("servicio", "http_status")
    readonly_fields = [f.name for f in LogIntegracion._meta.fields]
