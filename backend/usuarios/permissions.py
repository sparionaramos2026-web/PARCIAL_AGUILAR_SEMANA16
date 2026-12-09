"""Permisos por rol (RF-02, RNF-07). Un superusuario cuenta como ADMIN."""
from rest_framework.permissions import BasePermission

ADMIN, CAJERO, ALMACENERO = "ADMIN", "CAJERO", "ALMACENERO"


def roles(*permitidos):
    class _PorRol(BasePermission):
        def has_permission(self, request, view):
            u = request.user
            return bool(u and u.is_authenticated and u.tiene_rol(*permitidos))

    _PorRol.__name__ = "Rol_" + "_".join(permitidos)
    return _PorRol
