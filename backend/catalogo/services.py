from decimal import Decimal


def stock_en_presentacion(cantidad_base, presentacion):
    """RF-11: 250 unidades en Caja x100 -> "2 cajas + 50 unid."."""
    cantidad_base = Decimal(cantidad_base)
    factor = Decimal(presentacion.factor)
    unidad = presentacion.producto.unidad_base
    if factor == 1:
        return f"{_num(cantidad_base)} {unidad}"
    enteras = int(cantidad_base // factor)
    sueltas = cantidad_base % factor
    texto = f"{enteras} × {presentacion.nombre}"
    if sueltas:
        texto += f" + {_num(sueltas)} {unidad}"
    return texto


def advertencia_precio(presentacion):
    """Si la presentación sale más cara por unidad base que la unidad suelta, se advierte."""
    if presentacion.es_base or not presentacion.producto_id:
        return None
    base = presentacion.producto.presentaciones.filter(es_base=True).first()
    if not base:
        return None
    por_unidad = presentacion.precio_venta / presentacion.factor
    if por_unidad > base.precio_venta:
        return (
            f"{presentacion.nombre} cuesta S/ {por_unidad:.2f} por {presentacion.producto.unidad_base}, "
            f"más que la unidad suelta (S/ {base.precio_venta:.2f})."
        )
    return None


def _num(valor):
    valor = Decimal(valor).normalize()
    return f"{valor:f}"
