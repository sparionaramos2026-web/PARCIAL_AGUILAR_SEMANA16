from decimal import Decimal as D

import httpx
import respx
from rest_framework.test import APIClient

from catalogo.services import stock_en_presentacion


def cliente_api(usuario):
    c = APIClient()
    c.force_authenticate(usuario)
    return c


def test_login_jwt(cajero):
    c = APIClient()
    assert c.post("/api/v1/auth/login/", {"username": "cajero", "password": "x-clave-123"}).status_code == 200
    assert c.post("/api/v1/auth/login/", {"username": "cajero", "password": "mal"}).status_code == 401


def test_permisos_por_rol(cajero, admin):
    assert cliente_api(cajero).get("/api/v1/ordenes-compra/").status_code == 403
    assert cliente_api(cajero).get("/api/v1/dashboard/resumen/").status_code == 403
    assert cliente_api(admin).get("/api/v1/ordenes-compra/").status_code == 200


def test_stock_en_presentacion(clavo):
    _, (unidad, caja) = clavo
    assert stock_en_presentacion(D(250), caja) == "2 × Caja x100 + 50 unidad"
    assert stock_en_presentacion(D(250), unidad) == "250 unidad"


def test_busqueda_pos_con_stock_por_almacen(clavo, cajero):
    r = cliente_api(cajero).get("/api/v1/productos/buscar/?q=clavo").json()
    assert r[0]["codigo"] == "CLA-001"
    central = r[0]["stock"][0]
    assert central["cantidad"] == "250.0000"
    assert "costo_promedio" not in r[0]  # el cajero no ve costos


@respx.mock
def test_post_ventas_devuelve_alertas(cemento, central, cajero):
    respx.post("https://nubefact.test/api/v1/demo").mock(side_effect=httpx.ConnectError("caído"))
    r = cliente_api(cajero).post("/api/v1/ventas/", {
        "almacen_id": central.id, "tipo_comprobante": "03",
        "cliente": {"tipo_documento": "-"},
        "items": [{"presentacion_id": cemento[1][0].id, "cantidad": 3}]}, format="json")
    assert r.status_code == 201, r.content
    datos = r.json()
    assert datos["total"] == "88.50"
    assert datos["comprobante"]["estado"] == "PENDIENTE_ENVIO"  # plan B: la venta y la alerta siguen
    assert datos["alertas"][0]["stock_actual"] == "9" and datos["alertas"][0]["cantidad_sugerida"] == "41"


def test_venta_sin_stock_responde_409(cemento, central, cajero):
    r = cliente_api(cajero).post("/api/v1/ventas/", {
        "almacen_id": central.id, "tipo_comprobante": "03", "cliente": {"tipo_documento": "-"},
        "items": [{"presentacion_id": cemento[1][0].id, "cantidad": 99}]}, format="json")
    assert r.status_code == 409 and "Stock insuficiente en Almacén Central" in r.json()["detail"]
