"""Series, emisión, reintentos, consulta y anulación de comprobantes (RF-17 a RF-21, RNF-05)."""
import logging

from django.conf import settings
from django.db import transaction
from django.db.models import F

from .http import ServicioNoDisponible
from .cdr import notas_cdr
from .config import config
from .letras import monto_en_letras
from .models import Comprobante, Serie
from .proveedores import get_proveedor

log = logging.getLogger(__name__)
E = Comprobante.Estado


def serie_para(tipo):
    c = config()
    return c.serie_factura if tipo == Serie.Tipo.FACTURA else c.serie_boleta


def siguiente_numero(tipo):
    """RF-18: bloquea la fila de la serie; el correlativo nunca se repite."""
    nombre = serie_para(tipo)
    ultimo = settings.SERIE_FACTURA_ULTIMO if tipo == Serie.Tipo.FACTURA else settings.SERIE_BOLETA_ULTIMO
    Serie.objects.get_or_create(serie=nombre, defaults={"tipo_comprobante": tipo, "correlativo_actual": ultimo})
    serie = Serie.objects.select_for_update().get(serie=nombre)
    serie.correlativo_actual = F("correlativo_actual") + 1
    serie.save(update_fields=["correlativo_actual"])
    serie.refresh_from_db(fields=["correlativo_actual"])
    return serie.serie, serie.correlativo_actual


def crear_comprobante(venta, tipo):
    """Se llama dentro de la transacción de la venta: reserva serie y número, sin llamar a internet."""
    serie, numero = siguiente_numero(tipo)
    return Comprobante.objects.create(
        venta=venta, tipo=tipo, serie=serie, numero=numero, usuario=venta.usuario,
        proveedor=config().proveedor.upper(), monto_letras=monto_en_letras(venta.total),
    )


def emitir_comprobante(comprobante_id):
    """Envía al proveedor. Se llama después del commit de la venta, nunca dentro.
    Si el proveedor no responde, el comprobante queda PENDIENTE_ENVIO (RNF-05)."""
    comprobante = Comprobante.objects.select_related("venta__cliente", "venta__almacen").get(pk=comprobante_id)
    if comprobante.estado not in (E.PENDIENTE_ENVIO,):
        return comprobante
    proveedor = get_proveedor(comprobante.proveedor)
    comprobante.intentos += 1
    try:
        resultado = proveedor.emitir(comprobante)
        if resultado.ya_existe:
            resultado = proveedor.consultar(comprobante)
    except ServicioNoDisponible as exc:
        comprobante.sunat_descripcion = f"Proveedor sin respuesta ({exc}). Se reintentará."
        comprobante.save(update_fields=["intentos", "sunat_descripcion"])
        return comprobante
    except Exception:  # un error inesperado no debe tumbar la venta ya guardada
        log.exception("Error inesperado al emitir %s", comprobante.codigo)
        comprobante.sunat_descripcion = "Error inesperado al emitir. Se reintentará."
        comprobante.save(update_fields=["intentos", "sunat_descripcion"])
        return comprobante
    _aplicar(comprobante, resultado)
    return comprobante


def consultar_comprobante(comprobante):
    resultado = get_proveedor(comprobante.proveedor).consultar(comprobante)
    if comprobante.estado != E.ANULADO:
        _aplicar(comprobante, resultado)
    return comprobante


def reenviar(comprobante):
    """RF-19: si ya llegó al proveedor (ENVIADO) se consulta; si no, se vuelve a enviar."""
    if comprobante.estado == E.ENVIADO:
        return consultar_comprobante(comprobante)
    if comprobante.estado == E.PENDIENTE_ENVIO:
        return emitir_comprobante(comprobante.pk)
    return comprobante


def reenviar_pendientes():
    procesados = []
    for c in Comprobante.objects.filter(estado__in=[E.PENDIENTE_ENVIO, E.ENVIADO],
                                        intentos__lt=settings.COMPROBANTE_MAX_INTENTOS).order_by("id"):
        try:
            procesados.append(reenviar(c))
        except ServicioNoDisponible:
            pass
    return procesados


@transaction.atomic
def anular(comprobante, motivo, usuario):
    """RF-21: comunicación de baja y devolución del stock al kardex."""
    from ventas.services import anular_venta

    if comprobante.estado == E.ANULADO:
        raise ValueError("El comprobante ya está anulado.")
    if comprobante.estado in (E.ACEPTADO, E.ENVIADO):
        resultado = get_proveedor(comprobante.proveedor).anular(comprobante, motivo)
        if resultado.estado != "ANULADO":
            raise ValueError(f"El proveedor rechazó la anulación: {resultado.descripcion}")
        comprobante.sunat_descripcion = resultado.descripcion
    else:
        # Nunca llegó a SUNAT: basta con anularlo localmente.
        comprobante.sunat_descripcion = f"Anulado antes de enviarse a SUNAT. Motivo: {motivo}"
    comprobante.estado = E.ANULADO
    comprobante.save(update_fields=["estado", "sunat_descripcion"])
    anular_venta(comprobante.venta, usuario, motivo)
    return comprobante


def _aplicar(comprobante, r):
    comprobante.estado = r.estado
    comprobante.aceptada_por_sunat = r.aceptado
    comprobante.sunat_codigo = r.codigo[:10]
    comprobante.sunat_descripcion = r.descripcion
    for campo, valor in (("hash", r.hash), ("enlace", r.enlace), ("enlace_pdf", r.enlace_pdf), ("enlace_xml", r.enlace_xml),
                         ("enlace_cdr", r.enlace_cdr), ("cadena_qr", r.cadena_qr)):
        if valor:
            setattr(comprobante, campo, valor)
    if "OBSERVACIONES" in r.descripcion.upper() and not comprobante.sunat_observaciones:
        comprobante.sunat_observaciones = (r.raw.get("sunat_note") or "").strip() or (
            notas_cdr(comprobante.enlace_cdr) if comprobante.enlace_cdr else "")
    comprobante.save()
