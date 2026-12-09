import threading
from decimal import Decimal as D

import pytest
from django.db import connection

from inventario.models import AlertaStock, MovimientoKardex, StockAlmacen
from inventario.services import StockInsuficiente
from ventas.models import Venta
from ventas.services import Linea, VentaInvalida, calcular_linea, registrar_venta


def stock(producto, almacen):
    return StockAlmacen.objects.get(producto=producto, almacen=almacen).cantidad


def test_vender_2_cajas_descuenta_200_unidades(clavo, central, varios, cajero):
    producto, (unidad, caja) = clavo
    venta, comprobante, _ = registrar_venta(central, varios, [Linea(caja, D(2))], cajero)
    assert stock(producto, central) == 50
    assert venta.total == D("16.00")  # precio de la caja, no 200 × 0.10
    mov = MovimientoKardex.objects.filter(tipo="SALIDA_VENTA").get()
    assert (mov.cantidad, mov.saldo_cantidad, mov.documento_id) == (200, 50, str(venta.id))
    assert comprobante.serie == "B001" and comprobante.estado == "PENDIENTE_ENVIO"


def test_stock_insuficiente_no_guarda_nada(clavo, cemento, central, varios, cajero):
    _, (unidad, caja) = clavo
    _, (bolsa,) = cemento
    with pytest.raises(StockInsuficiente) as exc:
        registrar_venta(central, varios, [Linea(bolsa, D(1)), Linea(caja, D(3))], cajero)
    assert "Almacén Central" in str(exc.value)
    assert Venta.objects.count() == 0
    assert stock(clavo[0], central) == 250 and stock(cemento[0], central) == 12
    assert not MovimientoKardex.objects.filter(tipo="SALIDA_VENTA").exists()


def test_totales_igv_incluido():
    assert calcular_linea(D("29.50"), 3) == {"valor_unitario": D("25.0000"), "subtotal": D("75.00"),
                                             "igv": D("13.50"), "total": D("88.50")}


def test_alerta_al_llegar_al_minimo_y_sin_duplicados(cemento, central, varios, cajero):
    producto, (bolsa,) = cemento
    _, _, alertas = registrar_venta(central, varios, [Linea(bolsa, D(1))], cajero)
    assert alertas == []  # queda en 11, sobre el mínimo
    _, _, alertas = registrar_venta(central, varios, [Linea(bolsa, D(1))], cajero)
    assert len(alertas) == 1 and alertas[0].stock_al_alertar == 10  # en el mínimo
    _, _, alertas = registrar_venta(central, varios, [Linea(bolsa, D(1))], cajero)
    assert alertas == []
    assert AlertaStock.objects.count() == 1


def test_factura_exige_ruc(cemento, central, cliente_dni, cajero):
    with pytest.raises(VentaInvalida):
        registrar_venta(central, cliente_dni, [Linea(cemento[1][0], D(1))], cajero, tipo_comprobante="01")
    assert Venta.objects.count() == 0


@pytest.mark.django_db(transaction=True)
def test_dos_ventas_simultaneas_del_ultimo_stock(cemento, central, varios, cajero):
    producto, (bolsa,) = cemento
    StockAlmacen.objects.filter(producto=producto).update(cantidad=1, stock_minimo=0, stock_maximo=0)
    resultados, barrera = [], threading.Barrier(2)

    def vender():
        barrera.wait()
        try:
            registrar_venta(central, varios, [Linea(bolsa, D(1))], cajero)
            resultados.append("ok")
        except StockInsuficiente:
            resultados.append("sin stock")
        finally:
            connection.close()

    hilos = [threading.Thread(target=vender) for _ in range(2)]
    [h.start() for h in hilos]
    [h.join() for h in hilos]
    assert sorted(resultados) == ["ok", "sin stock"]
    assert stock(producto, central) == 0
    assert Venta.objects.count() == 1
