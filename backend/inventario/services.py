"""Lógica de stock, kardex y alertas (RF-07 a RF-09, RF-22, RF-23, RF-25).

Las funciones que cambian stock esperan correr dentro de transaction.atomic
y bloquean la fila de StockAlmacen con select_for_update (RNF-01).
"""
import math
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from catalogo.models import Producto

from .models import AlertaStock, MovimientoKardex, StockAlmacen

T = MovimientoKardex.Tipo
CUATRO = Decimal("0.0001")


class StockInsuficiente(Exception):
    def __init__(self, producto, almacen, disponible=None):
        self.producto, self.almacen, self.disponible = producto, almacen, disponible
        super().__init__(f"Stock insuficiente en {almacen.nombre} para {producto.nombre}")


def stock_bloqueado(producto, almacen):
    StockAlmacen.objects.get_or_create(producto=producto, almacen=almacen)
    return StockAlmacen.objects.select_for_update().get(producto=producto, almacen=almacen)


def registrar_kardex(stock, tipo, cantidad, costo_unitario, usuario=None, documento_tipo="", documento_id="",
                     motivo="", fecha=None):
    """Guarda un movimiento con el saldo que quedó en `stock` (ya actualizado)."""
    costo_unitario = Decimal(costo_unitario).quantize(CUATRO)
    producto = Producto.objects.only("costo_promedio").get(pk=stock.producto_id)
    return MovimientoKardex.objects.create(
        fecha=fecha or timezone.now(),
        producto_id=stock.producto_id,
        almacen_id=stock.almacen_id,
        usuario=usuario,
        tipo=tipo,
        cantidad=cantidad,
        costo_unitario=costo_unitario,
        costo_total=(Decimal(cantidad) * costo_unitario).quantize(CUATRO),
        saldo_cantidad=stock.cantidad,
        saldo_costo_promedio=producto.costo_promedio,
        documento_tipo=documento_tipo,
        documento_id=str(documento_id or ""),
        motivo=motivo,
    )


@transaction.atomic
def salida(producto, almacen, cantidad_base, tipo, usuario=None, **doc):
    stock = stock_bloqueado(producto, almacen)
    if stock.cantidad < cantidad_base:
        raise StockInsuficiente(producto, almacen, stock.cantidad)
    stock.cantidad -= cantidad_base
    stock.save(update_fields=["cantidad"])
    registrar_kardex(stock, tipo, cantidad_base, producto.costo_promedio, usuario, **doc)
    return stock


@transaction.atomic
def entrada(producto, almacen, cantidad_base, tipo, usuario=None, costo_unitario=None, **doc):
    """Entrada de stock. Si trae costo (compra), recalcula el costo promedio ponderado (RF-23)."""
    stock = stock_bloqueado(producto, almacen)
    producto = Producto.objects.select_for_update().get(pk=producto.pk)
    if costo_unitario is not None:
        producto.costo_promedio = costo_promedio_ponderado(
            stock_total(producto), producto.costo_promedio, cantidad_base, Decimal(costo_unitario)
        )
        producto.save(update_fields=["costo_promedio"])
    stock.cantidad += cantidad_base
    stock.save(update_fields=["cantidad"])
    costo = producto.costo_promedio if costo_unitario is None else costo_unitario
    registrar_kardex(stock, tipo, cantidad_base, costo, usuario, **doc)
    return stock


def costo_promedio_ponderado(stock_actual, costo_actual, cantidad_recibida, costo_compra):
    total = stock_actual + cantidad_recibida
    if total <= 0:
        return Decimal(costo_compra).quantize(CUATRO)
    valor = stock_actual * costo_actual + cantidad_recibida * costo_compra
    return (valor / total).quantize(CUATRO, rounding=ROUND_HALF_UP)


def stock_total(producto):
    return StockAlmacen.objects.filter(producto=producto).aggregate(s=Sum("cantidad"))["s"] or Decimal("0")


@transaction.atomic
def transferir(producto, origen, destino, cantidad_base, usuario, motivo=""):
    """RF-08: salida en origen y entrada en destino en una sola transacción."""
    if origen == destino:
        raise ValueError("El almacén de origen y destino deben ser distintos.")
    doc = {"documento_tipo": "TRANSFERENCIA", "motivo": motivo or f"{origen} → {destino}"}
    salida(producto, origen, cantidad_base, T.TRANSFERENCIA_SALIDA, usuario, **doc)
    destino_stock = entrada(producto, destino, cantidad_base, T.TRANSFERENCIA_ENTRADA, usuario, **doc)
    evaluar_alerta(StockAlmacen.objects.get(producto=producto, almacen=origen))
    return destino_stock


@transaction.atomic
def ajustar(producto, almacen, cantidad_base, motivo, usuario):
    """RF-09: cantidad positiva suma, negativa resta. El motivo es obligatorio."""
    if not motivo:
        raise ValueError("El ajuste necesita un motivo.")
    doc = {"documento_tipo": "AJUSTE", "motivo": motivo}
    if cantidad_base >= 0:
        return entrada(producto, almacen, cantidad_base, T.AJUSTE_ENTRADA, usuario, **doc)
    stock = salida(producto, almacen, -cantidad_base, T.AJUSTE_SALIDA, usuario, **doc)
    evaluar_alerta(stock)
    return stock


def evaluar_alerta(stock):
    """RF-25: crea una alerta si el stock quedó en el mínimo o debajo; nunca dos abiertas."""
    if not stock.stock_minimo or stock.cantidad > stock.stock_minimo:
        return None
    abierta = AlertaStock.objects.filter(
        producto_id=stock.producto_id, almacen_id=stock.almacen_id,
        estado__in=[AlertaStock.Estado.PENDIENTE, AlertaStock.Estado.EN_ORDEN],
    ).exists()
    if abierta:
        return None
    return AlertaStock.objects.create(
        producto_id=stock.producto_id, almacen_id=stock.almacen_id, stock_al_alertar=stock.cantidad
    )


def presentacion_de_compra(producto):
    from compras.models import ProductoProveedor

    pp = ProductoProveedor.objects.filter(
        producto=producto, proveedor_id=producto.proveedor_preferido_id
    ).select_related("presentacion_compra").first()
    if pp:
        return pp.presentacion_compra
    return (producto.presentaciones.filter(es_compra=True).first()
            or producto.presentaciones.filter(es_base=True).first())


def cantidad_sugerida(stock):
    """Faltante hasta el máximo, en la presentación de compra, redondeado hacia arriba.
    Devuelve (presentacion, cantidad_en_presentacion)."""
    faltante = max(stock.stock_maximo - stock.cantidad, Decimal("0"))
    presentacion = presentacion_de_compra(stock.producto)
    return presentacion, Decimal(math.ceil(faltante / presentacion.factor))
