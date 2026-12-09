"""Registro y anulación de ventas (RF-12 a RF-15, RF-21, RNF-01)."""
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone

from catalogo.models import Presentacion
from inventario import services as inv
from inventario.models import MovimientoKardex

from .models import Cliente, DetalleVenta, Venta

IGV = Decimal("0.18")
DOS = Decimal("0.01")


def r2(valor):
    return Decimal(valor).quantize(DOS, rounding=ROUND_HALF_UP)


@dataclass
class Linea:
    presentacion: Presentacion
    cantidad: Decimal


def calcular_linea(precio_unitario, cantidad):
    """Los precios incluyen IGV. 29.50 × 3 -> subtotal 75.00, igv 13.50, total 88.50 (RF-14)."""
    total = r2(Decimal(precio_unitario) * Decimal(cantidad))
    subtotal = r2(total / (1 + IGV))
    return {
        "valor_unitario": (Decimal(precio_unitario) / (1 + IGV)).quantize(Decimal("0.0001"), ROUND_HALF_UP),
        "subtotal": subtotal,
        "igv": total - subtotal,
        "total": total,
    }


class VentaInvalida(Exception):
    pass


def validar_cliente(tipo_comprobante, cliente):
    """RF-15: factura exige RUC de 11 dígitos; boleta acepta DNI o varios."""
    tipo, num = cliente.tipo_documento, cliente.numero_documento
    if tipo_comprobante == "01":
        if tipo != Cliente.TipoDoc.RUC or not (len(num) == 11 and num.isdigit() and num[:2] in ("10", "20")):
            raise VentaInvalida("La factura necesita un RUC válido de 11 dígitos.")
    elif tipo == Cliente.TipoDoc.DNI and not (len(num) == 8 and num.isdigit()):
        raise VentaInvalida("El DNI debe tener 8 dígitos.")


def cliente_varios():
    cliente, _ = Cliente.objects.get_or_create(
        tipo_documento=Cliente.TipoDoc.VARIOS, numero_documento="-", defaults={"razon_social": "CLIENTES VARIOS"}
    )
    return cliente


@transaction.atomic
def registrar_venta(almacen, cliente, lineas, usuario, tipo_comprobante="03", emitir=True, fecha=None):
    """Descuenta stock, registra kardex, evalúa alertas y reserva el número del comprobante.
    Todo en una transacción: si un ítem falla, no se guarda nada.
    Devuelve (venta, comprobante | None, alertas_nuevas)."""
    if not lineas:
        raise VentaInvalida("La venta no tiene productos.")
    validar_cliente(tipo_comprobante, cliente)
    venta = Venta.objects.create(cliente=cliente, almacen=almacen, usuario=usuario, fecha=fecha or timezone.now())
    alertas = []
    # Bloquear en orden de producto evita interbloqueos entre ventas simultáneas.
    for linea in sorted(lineas, key=lambda l: l.presentacion.producto_id):
        p = linea.presentacion
        producto = p.producto
        if linea.cantidad <= 0:
            raise VentaInvalida("La cantidad debe ser mayor que 0.")
        cantidad_base = linea.cantidad * p.factor
        stock = inv.salida(
            producto, almacen, cantidad_base, MovimientoKardex.Tipo.SALIDA_VENTA, usuario,
            documento_tipo="VENTA", documento_id=venta.pk, fecha=venta.fecha,
        )
        montos = calcular_linea(p.precio_venta, linea.cantidad)
        DetalleVenta.objects.create(
            venta=venta, producto=producto, presentacion=p, cantidad=linea.cantidad, cantidad_base=cantidad_base,
            precio_unitario=p.precio_venta, costo_unitario=producto.costo_promedio, **montos,
        )
        alerta = inv.evaluar_alerta(stock)
        if alerta:
            alertas.append(alerta)
    calcular_totales(venta)
    comprobante = None
    if emitir:
        from facturacion.services import crear_comprobante
        comprobante = crear_comprobante(venta, tipo_comprobante)
    return venta, comprobante, alertas


def calcular_totales(venta):
    detalles = list(venta.detalles.all())
    venta.total = sum((d.total for d in detalles), Decimal("0"))
    venta.op_gravada = sum((d.subtotal for d in detalles), Decimal("0"))
    venta.igv = venta.total - venta.op_gravada
    venta.costo_total = sum((d.costo_unitario * d.cantidad_base for d in detalles), Decimal("0"))
    venta.margen = r2(venta.op_gravada - venta.costo_total)
    venta.save(update_fields=["total", "op_gravada", "igv", "costo_total", "margen"])


@transaction.atomic
def anular_venta(venta, usuario, motivo):
    """RF-21: devuelve el stock con movimientos DEVOLUCION y marca la venta como ANULADA.
    El comprobante electrónico se anula aparte (facturacion.services.anular_comprobante)."""
    venta = Venta.objects.select_for_update().get(pk=venta.pk)
    if venta.estado == Venta.Estado.ANULADA:
        raise VentaInvalida("La venta ya está anulada.")
    for d in venta.detalles.select_related("producto"):
        inv.entrada(d.producto, venta.almacen, d.cantidad_base, MovimientoKardex.Tipo.DEVOLUCION, usuario,
                    documento_tipo="VENTA", documento_id=venta.pk, motivo=motivo)
    venta.estado = Venta.Estado.ANULADA
    venta.save(update_fields=["estado"])
    return venta
