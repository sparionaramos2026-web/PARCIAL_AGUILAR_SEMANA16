from django.conf import settings

from .models import Configuracion


def config():
    """Configuración del emisor. La primera vez se crea con los valores del .env."""
    obj, _ = Configuracion.objects.get_or_create(pk=1, defaults={
        "ruc": settings.EMPRESA_RUC, "razon_social": settings.EMPRESA_RAZON_SOCIAL,
        "nombre_comercial": settings.EMPRESA_NOMBRE_COMERCIAL, "direccion": settings.EMPRESA_DIRECCION,
        "departamento": settings.EMPRESA_DEPARTAMENTO, "provincia": settings.EMPRESA_PROVINCIA,
        "distrito": settings.EMPRESA_DISTRITO, "serie_boleta": settings.SERIE_BOLETA,
        "serie_factura": settings.SERIE_FACTURA, "proveedor": settings.FACTURACION_PROVEEDOR.lower(),
    })
    return obj
