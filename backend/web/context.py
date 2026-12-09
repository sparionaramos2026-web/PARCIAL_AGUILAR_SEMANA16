MENU = [
    ("pos", "Punto de venta", ("ADMIN", "CAJERO")),
    ("dashboard", "Dashboard", ("ADMIN",)),
    ("alertas", "Alertas", ("ADMIN", "ALMACENERO")),
    ("compras", "Órdenes de compra", ("ADMIN", "ALMACENERO")),
    ("kardex", "Kardex", ("ADMIN", "ALMACENERO")),
    ("productos", "Productos y stock", ("ADMIN", "ALMACENERO")),
    ("comprobantes", "Comprobantes", ("ADMIN", "CAJERO")),
    ("configuracion", "Configuración", ("ADMIN",)),
]


def empresa(request):
    u = request.user
    menu = []
    if u.is_authenticated:
        menu = [(url, texto) for url, texto, roles in MENU if u.tiene_rol(*roles)]
    from facturacion.config import config
    e = config()
    return {"EMPRESA": e.nombre_comercial, "EMPRESA_RUC": e.ruc, "MENU": menu}
