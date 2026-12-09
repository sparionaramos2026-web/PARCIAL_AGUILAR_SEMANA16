import threading
from datetime import datetime
from decimal import Decimal as D

import httpx
import pytest
import respx
from django.db import connection, transaction
from django.utils import timezone

from facturacion.letras import monto_en_letras
from facturacion.models import Comprobante, LogIntegracion
from facturacion.proveedores.nubefact import NubefactAdapter
from facturacion.services import emitir_comprobante, reenviar_pendientes, siguiente_numero
from ventas.models import Cliente, Venta
from ventas.services import Linea, registrar_venta

RUTA = "https://nubefact.test/api/v1/demo"


@pytest.fixture
def factura(cemento, central, cajero):
    cliente = Cliente.objects.create(tipo_documento="6", numero_documento="20123456789",
                                     razon_social="CONSTRUCTORA EJEMPLO S.A.C.", direccion="AV. REAL 100")
    fecha = timezone.make_aware(datetime(2026, 12, 9, 10, 0))
    _, comprobante, _ = registrar_venta(central, cliente, [Linea(cemento[1][0], D(3))], cajero,
                                        tipo_comprobante="01", fecha=fecha)
    return comprobante


def test_json_nubefact_coincide_con_el_ejemplo(factura):
    p = NubefactAdapter().payload_emision(factura)
    assert {k: p[k] for k in ("operacion", "tipo_de_comprobante", "serie", "numero", "sunat_transaction",
                              "cliente_tipo_de_documento", "fecha_de_emision", "moneda", "total_gravada",
                              "total_igv", "total")} == {
        "operacion": "generar_comprobante", "tipo_de_comprobante": 1, "serie": "F001", "numero": 1,
        "sunat_transaction": 1, "cliente_tipo_de_documento": 6, "fecha_de_emision": "09-12-2026", "moneda": 1,
        "total_gravada": 75.00, "total_igv": 13.50, "total": 88.50}
    item = p["items"][0]
    assert item == {"unidad_de_medida": "NIU", "codigo": "CEM-001", "descripcion": "CEMENTO PORTLAND TIPO I 42.5 KG",
                    "cantidad": 3, "valor_unitario": 25.00, "precio_unitario": 29.50, "descuento": "",
                    "subtotal": 75.00, "tipo_de_igv": 1, "igv": 13.50, "total": 88.50,
                    "anticipo_regularizacion": False}
    assert p["observaciones"] == "Venta POS - Almacén Central"


@respx.mock
def test_emision_aceptada_guarda_estado_sunat(factura):
    ruta = respx.post(RUTA).mock(return_value=httpx.Response(200, json={
        "aceptada_por_sunat": True, "sunat_description": "La Factura numero F001-1, ha sido aceptada",
        "sunat_responsecode": "0", "enlace_del_pdf": "https://nubefact.test/f.pdf", "enlace_del_xml": "https://nubefact.test/f.xml",
        "enlace_del_cdr": "https://nubefact.test/f.cdr", "cadena_para_codigo_qr": "10463347714|01|F001|1|13.50|88.50",
        "codigo_hash": "abc123"}))
    c = emitir_comprobante(factura.pk)
    assert ruta.calls.last.request.headers["Authorization"] == 'Token token="token-prueba"'
    assert (c.estado, c.aceptada_por_sunat, c.hash, c.enlace_pdf) == ("ACEPTADO", True, "abc123", "https://nubefact.test/f.pdf")
    log = LogIntegracion.objects.get()
    assert log.http_status == 200 and "token-prueba" not in str(log.request_json)


@respx.mock
def test_timeout_deja_pendiente_y_la_venta_se_guarda(factura):
    respx.post(RUTA).mock(side_effect=httpx.ConnectTimeout("sin respuesta"))
    c = emitir_comprobante(factura.pk)
    assert c.estado == "PENDIENTE_ENVIO" and c.intentos == 1
    assert Venta.objects.filter(pk=factura.venta_id).exists()
    # La tarea de reintento lo envía cuando el proveedor vuelve
    respx.post(RUTA).mock(return_value=httpx.Response(200, json={"aceptada_por_sunat": True, "sunat_responsecode": "0"}))
    reenviar_pendientes()
    c.refresh_from_db()
    assert c.estado == "ACEPTADO" and c.intentos == 2


@respx.mock
def test_error_de_validacion_queda_rechazado(factura):
    respx.post(RUTA).mock(return_value=httpx.Response(400, json={"errors": "El RUC del cliente no es válido", "codigo": 20}))
    c = emitir_comprobante(factura.pk)
    assert c.estado == "RECHAZADO" and "RUC" in c.sunat_descripcion


def test_monto_en_letras():
    assert monto_en_letras(D("88.50")) == "SON OCHENTA Y OCHO CON 50/100 SOLES"
    assert monto_en_letras(D("21.00")) == "SON VEINTIUN CON 00/100 SOLES"


@pytest.mark.django_db(transaction=True)
def test_correlativo_no_se_repite_con_ventas_simultaneas():
    numeros, barrera = [], threading.Barrier(8)

    def tomar():
        barrera.wait()
        try:
            with transaction.atomic():
                numeros.append(siguiente_numero("03")[1])
        finally:
            connection.close()

    hilos = [threading.Thread(target=tomar) for _ in range(8)]
    [h.start() for h in hilos]
    [h.join() for h in hilos]
    assert sorted(numeros) == list(range(1, 9))


def test_observaciones_del_cdr_se_guardan(monkeypatch, cemento, central, varios, cajero):
    """Nubefact DEMO acepta 'con observaciones' y las notas solo vienen dentro del CDR."""
    import facturacion.services as fs
    from facturacion.proveedores.base import ResultadoEmision
    monkeypatch.setattr(fs, "notas_cdr", lambda url: "Nubefact DEMO · ESTE DOCUMENTO NO TIENE VALIDEZ LEGAL")
    from ventas.services import Linea, registrar_venta
    from decimal import Decimal as D
    _, comp, _ = registrar_venta(central, varios, [Linea(cemento[1][0], D(1))], cajero)
    fs._aplicar(comp, ResultadoEmision("ACEPTADO", aceptado=True, codigo="0", enlace_cdr="https://x.test/a.cdr",
                                       descripcion="La Boleta B001-1 ha sido ACEPTADA CON OBSERVACIONES"))
    comp.refresh_from_db()
    assert comp.sunat_observaciones == "Nubefact DEMO · ESTE DOCUMENTO NO TIENE VALIDEZ LEGAL"
