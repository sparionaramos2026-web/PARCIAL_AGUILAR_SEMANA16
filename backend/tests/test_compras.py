from decimal import Decimal as D

from compras.services import generar_oc_desde_alerta, recibir_orden
from inventario.models import AlertaStock, MovimientoKardex, StockAlmacen
from ventas.services import Linea, registrar_venta


def test_flujo_demo_venta_alerta_oc_recepcion(cemento, central, proveedor, varios, cajero, admin):
    producto, (bolsa,) = cemento
    _, _, alertas = registrar_venta(central, varios, [Linea(bolsa, D(3))], cajero)
    assert len(alertas) == 1

    orden = generar_oc_desde_alerta(alertas[0], admin)
    linea = orden.detalles.get()
    assert orden.proveedor == proveedor and orden.codigo == "OC-000001"
    assert linea.cantidad == 41  # 50 − 9
    assert AlertaStock.objects.get().estado == "EN_ORDEN"
    # Una segunda llamada no duplica la orden
    assert generar_oc_desde_alerta(alertas[0], admin) == orden

    # Recibir a 22.00 la bolsa: (9 × 20 + 41 × 22) / 50 = 21.64
    linea.costo_unitario = D("22.00")
    linea.save()
    recibir_orden(orden, admin)
    assert StockAlmacen.objects.get(producto=producto, almacen=central).cantidad == 50
    producto.refresh_from_db()
    assert producto.costo_promedio == D("21.6400")
    assert AlertaStock.objects.get().estado == "ATENDIDA"
    entrada = MovimientoKardex.objects.filter(tipo="ENTRADA_COMPRA", documento_id="OC-000001").get()
    assert (entrada.cantidad, entrada.saldo_cantidad, entrada.saldo_costo_promedio) == (41, 50, D("21.6400"))
