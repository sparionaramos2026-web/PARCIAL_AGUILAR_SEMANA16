from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Usuario


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    list_display = ("username", "nombre", "rol", "almacen_por_defecto", "is_active")
    fieldsets = UserAdmin.fieldsets + (("Ferretería", {"fields": ("nombre", "rol", "almacen_por_defecto")}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("Ferretería", {"fields": ("nombre", "rol", "almacen_por_defecto")}),)
