from decimal import Decimal as D

import pytest
from django.test import Client

from facturacion.config import config
from facturacion.models import Serie
from facturacion.serializers import ComprobanteSerializer
from ventas.services import Linea, registrar_venta


@pytest.fixture
def web_admin(admin):
    c = Client()
    c.force_login(admin)
    return c


def test_comprobante_impreso_tiene_todos_los_datos(web_admin, cemento, central, cliente_dni, cajero):
    _, comp, _ = registrar_venta(central, cliente_dni, [Linea(cemento[1][0], D(3))], cajero)
    comp.cadena_qr, comp.hash, comp.enlace = "10463347714|03|B001|1|13.50|88.50", "abc=", "https://nubefact.test/cpe/x"
    comp.save()
    html = web_admin.get(f"/comprobantes/{comp.pk}/?formato=a4").content.decode()
    for texto in ("Boleta de venta electrónica", "B001-00000001", "RUC 10463347714", "12345678", "CLIENTE DE PRUEBA",
                  "CEM-001", "UNIDAD", "25.0000", "29.50", "S/ 75.00", "S/ 13.50", "S/ 88.50",
                  "SON OCHENTA Y OCHO CON 50/100 SOLES", "abc=", "<svg", "Ver en Nubefact"):
        assert texto in html, texto
    datos = ComprobanteSerializer(comp).data
    assert datos["qr"].startswith("data:image/svg+xml;base64,") and datos["ver"] == f"/comprobantes/{comp.pk}/"


def test_comprobante_por_defecto_es_ticket_80mm(web_admin, cemento, central, cliente_dni, cajero):
    _, comp, _ = registrar_venta(central, cliente_dni, [Linea(cemento[1][0], D(3))], cajero)
    comp.cadena_qr, comp.hash = "10463347714|03|B001|1|13.50|88.50", "abc="
    comp.save()
    html = web_admin.get(f"/comprobantes/{comp.pk}/").content.decode()
    assert 'class="recibo"' in html and 'class="hoja"' not in html
    for texto in ("Boleta de venta electrónica", "B001-00000001", "RUC 10463347714", "12345678", "CLIENTE DE PRUEBA",
                  "3 unidad × 29.50", "88.50", "SON OCHENTA Y OCHO CON 50/100 SOLES", "Hash abc=", "<svg"):
        assert texto in html, texto
    assert "window.print()" in web_admin.get(f"/comprobantes/{comp.pk}/?imprimir=1").content.decode()


def test_dashboard_compara_con_periodo_anterior(web_admin, cemento, central, varios, cajero):
    registrar_venta(central, varios, [Linea(cemento[1][0], D(2))], cajero)
    html = web_admin.get("/dashboard/").content.decode()
    assert "Ventas por día" in html and "barra-dia" in html and "Bajo el mínimo" in html
    assert "Sin periodo anterior para comparar" in html  # no hubo ventas los 30 días previos


def test_configurar_series(web_admin, cemento, central, varios, cajero):
    r = web_admin.post("/configuracion/", {
        "nombre_comercial": "Ferretería", "razon_social": "EMPRESA SAC", "ruc": "20123456789",
        "direccion": "Jr. Loreto 456", "distrito": "", "provincia": "", "departamento": "", "telefono": "",
        "email": "", "proveedor": "nubefact", "serie_boleta": "b002", "serie_factura": "F002",
        "ultimo_boleta": "40", "ultimo_factura": "0"})
    assert r.status_code == 302
    assert config().serie_boleta == "B002" and Serie.objects.get(serie="B002").correlativo_actual == 40
    _, comp, _ = registrar_venta(central, varios, [Linea(cemento[1][0], D(1))], cajero)
    assert comp.codigo == "B002-00000041"
    # No se puede bajar el correlativo por debajo de lo ya emitido, ni usar una serie mal formada
    r = web_admin.post("/configuracion/", {
        "nombre_comercial": "Ferretería", "razon_social": "EMPRESA SAC", "ruc": "20123456789", "direccion": "x",
        "proveedor": "nubefact", "serie_boleta": "B002", "serie_factura": "X01", "ultimo_boleta": "3", "ultimo_factura": "0"})
    form = r.context["form"]
    assert "ultimo_boleta" in form.errors and "serie_factura" in form.errors


def test_paginacion_kardex(web_admin, clavo):
    html = web_admin.get("/kardex/").content.decode()
    assert "Mostrando" in html and "movimientos" in html


def test_comprobantes_detalle_en_panel_lateral(web_admin, cemento, central, varios, cajero):
    _, comp, _ = registrar_venta(central, varios, [Linea(cemento[1][0], D(1))], cajero)
    comp.estado, comp.sunat_observaciones = "ACEPTADO", "Nubefact DEMO · ESTE DOCUMENTO NO TIENE VALIDEZ LEGAL"
    comp.save()
    html = web_admin.get("/comprobantes/").content.decode()
    assert f'id="det-{comp.pk}"' in html and f'data-ver="{comp.pk}"' in html
    assert "Consultar en SUNAT" in html and "NO TIENE VALIDEZ LEGAL" in html


def test_dashboard_tiene_pestanas_graficos_y_tablas(web_admin, cemento, central, varios, cajero):
    registrar_venta(central, varios, [Linea(cemento[1][0], D(2))], cajero)
    html = web_admin.get("/dashboard/").content.decode()
    for texto in ('id="tab-graficos"', 'id="tab-tablas"', "Ventas por hora", "Venta por almacén",
                  "Stock frente al mínimo", "Los 10 productos que más margen dejan", "Top 10 por rotación"):
        assert texto in html, texto
