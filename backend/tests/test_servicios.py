from decimal import Decimal as D

import httpx
import pytest
import respx

from catalogo.models import Presentacion
from catalogo.services import advertencia_precio
from compras import services as compras
from dashboard import services as dash
from facturacion import services as fact
from inventario import services as inv
from inventario.models import AlertaStock, MovimientoKardex, StockAlmacen
from ventas.models import Venta
from ventas.services import Linea, registrar_venta

RUTA = "https://nubefact.test/api/v1/demo"


def test_advertencia_si_la_caja_sale_mas_cara(clavo):
    producto, (unidad, caja) = clavo
    assert advertencia_precio(caja) is None
    cara = Presentacion.objects.create(producto=producto, nombre="Caja x10", factor=10, precio_venta=D("1.50"))
    assert "más que la unidad suelta" in advertencia_precio(cara)


def test_transferencia_y_ajuste_quedan_en_kardex(clavo, almacenes, admin):
    producto, _ = clavo
    central, tienda = almacenes
    StockAlmacen.objects.create(producto=producto, almacen=tienda, stock_minimo=0, stock_maximo=0)
    inv.transferir(producto, central, tienda, D(100), admin)
    assert StockAlmacen.objects.get(producto=producto, almacen=tienda).cantidad == 100
    assert StockAlmacen.objects.get(producto=producto, almacen=central).cantidad == 150
    inv.ajustar(producto, central, D(-5), "Merma por óxido", admin)
    ajuste = MovimientoKardex.objects.get(tipo="AJUSTE_SALIDA")
    assert (ajuste.motivo, ajuste.usuario, ajuste.saldo_cantidad) == ("Merma por óxido", admin, 145)
    with pytest.raises(ValueError):
        inv.ajustar(producto, central, D(1), "", admin)
    with pytest.raises(inv.StockInsuficiente):
        inv.transferir(producto, central, tienda, D(1000), admin)


def test_dashboard_resumen_rentabilidad_y_criticos(cemento, clavo, central, varios, cajero):
    _, (bolsa,) = cemento
    _, (unidad, caja) = clavo
    registrar_venta(central, varios, [Linea(bolsa, D(3)), Linea(caja, D(1))], cajero)
    r = dash.resumen()
    assert r["ventas"] == D("96.50") and r["num_ventas"] == 1 and r["num_criticos"] == 1
    # cemento: 75.00 − 3 × 20.00 = 15.00 ; clavo: 6.78 − 100 × 0.05 = 1.78
    margenes = {p["codigo"]: p["margen"] for p in dash.rentabilidad()["productos"]}
    assert margenes == {"CEM-001": D("15.00"), "CLA-001": D("1.78")}
    assert r["margen"] == D("16.78")
    criticos = dash.criticos()
    assert [c["stock"].producto.codigo for c in criticos] == ["CEM-001"]
    assert criticos[0]["alerta"].estado == "PENDIENTE"
    top = dash.top_rotacion()
    # El inventario inicial entró dentro del periodo, así que el stock al inicio era 0.
    # clavo: 100 / ((0 + 150) / 2) = 1.33 ; cemento: 3 / ((0 + 9) / 2) = 0.67
    assert [(f["codigo"], f["rotacion"]) for f in top] == [("CLA-001", D("1.33")), ("CEM-001", D("0.67"))]
    assert sum(d["total"] for d in dash.ventas_por_dia()) == D("96.50")


def test_anular_comprobante_pendiente_devuelve_stock(cemento, central, varios, cajero, admin):
    producto, (bolsa,) = cemento
    venta, comprobante, _ = registrar_venta(central, varios, [Linea(bolsa, D(2))], cajero)
    fact.anular(comprobante, "Error en el precio", admin)
    comprobante.refresh_from_db()
    assert comprobante.estado == "ANULADO"
    assert Venta.objects.get(pk=venta.pk).estado == "ANULADA"
    assert StockAlmacen.objects.get(producto=producto, almacen=central).cantidad == 12
    assert MovimientoKardex.objects.filter(tipo="DEVOLUCION").count() == 1
    with pytest.raises(ValueError):
        fact.anular(comprobante, "otra vez", admin)


@respx.mock
def test_anular_comprobante_aceptado_envia_baja(cemento, central, varios, cajero, admin):
    _, (bolsa,) = cemento
    _, comprobante, _ = registrar_venta(central, varios, [Linea(bolsa, D(1))], cajero)
    respx.post(RUTA).mock(side_effect=[
        httpx.Response(200, json={"aceptada_por_sunat": True, "sunat_responsecode": "0"}),
        httpx.Response(200, json={"sunat_ticket_numero": "1700000000001", "aceptada_por_sunat": False}),
    ])
    fact.emitir_comprobante(comprobante.pk)
    comprobante.refresh_from_db()
    fact.anular(comprobante, "Error en el precio", admin)
    comprobante.refresh_from_db()
    assert comprobante.estado == "ANULADO" and "1700000000001" in comprobante.sunat_descripcion


@respx.mock
def test_enviado_sin_respuesta_sunat_se_consulta_al_reintentar(cemento, central, varios, cajero):
    _, (bolsa,) = cemento
    _, comprobante, _ = registrar_venta(central, varios, [Linea(bolsa, D(1))], cajero)
    ruta = respx.post(RUTA).mock(side_effect=[
        httpx.Response(200, json={"aceptada_por_sunat": False, "sunat_responsecode": ""}),
        httpx.Response(200, json={"aceptada_por_sunat": True, "sunat_responsecode": "0"}),
    ])
    assert fact.emitir_comprobante(comprobante.pk).estado == "ENVIADO"
    fact.reenviar_pendientes()
    comprobante.refresh_from_db()
    assert comprobante.estado == "ACEPTADO"
    assert ruta.calls.last.request.content.find(b"consultar_comprobante") > 0


def test_orden_estados_y_anulacion_reabre_alerta(cemento, central, varios, cajero, admin):
    _, (bolsa,) = cemento
    _, _, alertas = registrar_venta(central, varios, [Linea(bolsa, D(2))], cajero)
    orden = compras.generar_oc_desde_alerta(alertas[0], admin)
    compras.enviar(orden)
    orden.refresh_from_db()
    assert orden.estado == "ENVIADA" and orden.total == (orden.subtotal * D("1.18")).quantize(D("0.01"))
    with pytest.raises(compras.OrdenInvalida):
        compras.enviar(orden)
    compras.anular(orden)
    assert AlertaStock.objects.get().estado == "PENDIENTE"
