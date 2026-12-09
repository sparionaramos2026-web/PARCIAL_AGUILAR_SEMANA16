from django.contrib.auth.models import AbstractUser
from django.db import models


class Usuario(AbstractUser):
    class Rol(models.TextChoices):
        ADMIN = "ADMIN", "Administrador"
        CAJERO = "CAJERO", "Cajero"
        ALMACENERO = "ALMACENERO", "Almacenero"

    nombre = models.CharField(max_length=120, blank=True)
    rol = models.CharField(max_length=12, choices=Rol.choices, default=Rol.CAJERO)
    almacen_por_defecto = models.ForeignKey(
        "inventario.Almacen", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    def tiene_rol(self, *roles):
        return self.is_superuser or self.rol in roles

    def __str__(self):
        return self.nombre or self.username
