"""Órdenes de compra (RF-26 a RF-28)."""
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction

from inventario import services as inv
from inventario.models import AlertaStock, MovimientoKardex, StockAlmacen

from .models import DetalleOrdenCompra, OrdenCompra, ProductoProveedor

IGV = Decimal("0.18")
E = OrdenCompra.Estado


class OrdenInvalida(Exception):
    pass


def siguiente_codigo():
    ultimo = OrdenCompra.objects.select_for_update().order_by("-id").values_list("codigo", flat=True).first()
    n = int(ultimo.split("-")[1]) + 1 if ultimo else 1
    return f"OC-{n:06d}"


@transaction.atomic
def generar_oc_desde_alerta(alerta, usuario):
    """Usa el proveedor preferido y la cantidad sugerida. Si ya hay una OC en borrador
    para ese proveedor y almacén, agrega la línea ahí."""
    alerta = AlertaStock.objects.select_for_update().select_related("producto", "almacen").get(pk=alerta.pk)
    if alerta.estado != AlertaStock.Estado.PENDIENTE:
        if alerta.orden_compra_id:
            return alerta.orden_compra
        raise OrdenInvalida("La alerta ya fue atendida.")
    producto = alerta.producto
    if not producto.proveedor_preferido_id:
        raise OrdenInvalida(f"{producto.nombre} no tiene proveedor preferido.")
    pp = ProductoProveedor.objects.filter(producto=producto, proveedor_id=producto.proveedor_preferido_id).first()
    if not pp:
        raise OrdenInvalida(f"El proveedor preferido no tiene precio de compra para {producto.nombre}.")
    stock = StockAlmacen.objects.select_related("producto").get(producto=producto, almacen=alerta.almacen)
    presentacion, cantidad = inv.cantidad_sugerida(stock)
    if cantidad <= 0:
        raise OrdenInvalida("El stock ya está en el máximo; no hay nada que pedir.")

    orden = OrdenCompra.objects.filter(proveedor=pp.proveedor, almacen=alerta.almacen, estado=E.BORRADOR).first()
    if orden is None:
        orden = OrdenCompra.objects.create(codigo=siguiente_codigo(), proveedor=pp.proveedor,
                                           almacen=alerta.almacen, usuario=usuario)
    linea = orden.detalles.filter(producto=producto).first()
    if linea:
        linea.cantidad += cantidad
    else:
        linea = DetalleOrdenCompra(orden=orden, producto=producto, presentacion=presentacion,
                                   cantidad=cantidad, costo_unitario=pp.precio_compra)
    linea.cantidad_base = linea.cantidad * presentacion.factor
    linea.subtotal = (linea.cantidad * linea.costo_unitario).quantize(Decimal("0.01"), ROUND_HALF_UP)
    linea.save()
    recalcular(orden)
    alerta.estado = AlertaStock.Estado.EN_ORDEN
    alerta.orden_compra = orden
    alerta.save(update_fields=["estado", "orden_compra"])
    return orden


def recalcular(orden):
    orden.subtotal = sum((d.subtotal for d in orden.detalles.all()), Decimal("0"))
    orden.igv = (orden.subtotal * IGV).quantize(Decimal("0.01"), ROUND_HALF_UP)
    orden.total = orden.subtotal + orden.igv
    orden.save(update_fields=["subtotal", "igv", "total"])


@transaction.atomic
def enviar(orden):
    orden = OrdenCompra.objects.select_for_update().get(pk=orden.pk)
    if orden.estado != E.BORRADOR:
        raise OrdenInvalida("Solo se envía una orden en borrador.")
    if not orden.detalles.exists():
        raise OrdenInvalida("La orden no tiene productos.")
    orden.estado = E.ENVIADA
    orden.save(update_fields=["estado"])
    return orden


@transaction.atomic
def recibir_orden(orden, usuario):
    """Suma stock, registra ENTRADA_COMPRA con costo promedio ponderado y atiende las alertas."""
    orden = OrdenCompra.objects.select_for_update().get(pk=orden.pk)
    if orden.estado not in (E.BORRADOR, E.ENVIADA):
        raise OrdenInvalida("La orden ya fue recibida o anulada.")
    for d in orden.detalles.select_related("producto", "presentacion"):
        costo_base = d.costo_unitario / d.presentacion.factor
        inv.entrada(d.producto, orden.almacen, d.cantidad_base, MovimientoKardex.Tipo.ENTRADA_COMPRA, usuario,
                    costo_unitario=costo_base, documento_tipo="OC", documento_id=orden.codigo)
    orden.estado = E.RECIBIDA
    orden.save(update_fields=["estado"])
    orden.alertas.update(estado=AlertaStock.Estado.ATENDIDA)
    return orden


@transaction.atomic
def anular(orden):
    orden = OrdenCompra.objects.select_for_update().get(pk=orden.pk)
    if orden.estado not in (E.BORRADOR, E.ENVIADA):
        raise OrdenInvalida("Solo se anula una orden en borrador o enviada.")
    orden.estado = E.ANULADA
    orden.save(update_fields=["estado"])
    orden.alertas.update(estado=AlertaStock.Estado.PENDIENTE, orden_compra=None)
    return orden
