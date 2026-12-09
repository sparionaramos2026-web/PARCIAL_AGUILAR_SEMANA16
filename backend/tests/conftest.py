from decimal import Decimal as D

import pytest

from catalogo.models import Categoria, Presentacion, Producto
from compras.models import ProductoProveedor, Proveedor
from inventario import services as inv
from inventario.models import Almacen, MovimientoKardex, StockAlmacen
from usuarios.models import Usuario
from ventas.models import Cliente


@pytest.fixture(autouse=True)
def _config(settings):
    settings.NUBEFACT_RUTA = "https://nubefact.test/api/v1/demo"
    settings.NUBEFACT_TOKEN = "token-prueba"
    settings.FACTURACION_PROVEEDOR = "nubefact"
    settings.HTTP_REINTENTOS = 0
    settings.EMPRESA_RUC = "10463347714"
    settings.SERIE_FACTURA, settings.SERIE_BOLETA = "F001", "B001"
    settings.SERIE_FACTURA_ULTIMO = settings.SERIE_BOLETA_ULTIMO = 0
    settings.STORAGES = {**settings.STORAGES,
                         "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}}


@pytest.fixture
def almacenes(db):
    return Almacen.objects.create(nombre="Almacén Central"), Almacen.objects.create(nombre="Tienda")


@pytest.fixture
def central(almacenes):
    return almacenes[0]


@pytest.fixture
def cajero(db):
    return Usuario.objects.create_user("cajero", password="x-clave-123", rol="CAJERO")


@pytest.fixture
def admin(db):
    return Usuario.objects.create_user("jefe", password="x-clave-123", rol="ADMIN")


@pytest.fixture
def proveedor(db):
    return Proveedor.objects.create(ruc="20481234583", razon_social="Materiales del Valle S.A.C.")


def crear_producto(codigo, nombre, presentaciones, almacen, stock, minimo, maximo, costo, proveedor=None):
    cat, _ = Categoria.objects.get_or_create(nombre="General")
    p = Producto.objects.create(codigo=codigo, nombre=nombre, categoria=cat, unidad_base="unidad",
                                proveedor_preferido=proveedor)
    pres = [Presentacion.objects.create(producto=p, nombre=n, factor=f, precio_venta=D(precio), es_base=f == 1,
                                        es_compra=compra) for n, f, precio, compra in presentaciones]
    StockAlmacen.objects.create(producto=p, almacen=almacen, stock_minimo=minimo, stock_maximo=maximo)
    inv.entrada(p, almacen, D(stock), MovimientoKardex.Tipo.ENTRADA_COMPRA, costo_unitario=D(costo))
    p.refresh_from_db()
    if proveedor:
        compra = next(x for x in pres if x.es_compra)
        ProductoProveedor.objects.create(proveedor=proveedor, producto=p, presentacion_compra=compra,
                                         precio_compra=D(costo) * compra.factor)
    return p, pres


@pytest.fixture
def clavo(central):
    return crear_producto("CLA-001", "Clavo 2", [("Unidad", 1, "0.10", False), ("Caja x100", 100, "8.00", True)],
                          central, 250, 20, 1000, "0.05")


@pytest.fixture
def cemento(central, proveedor):
    return crear_producto("CEM-001", "Cemento Portland Tipo I 42.5 kg", [("Bolsa", 1, "29.50", True)],
                          central, 12, 10, 50, "20.00", proveedor)


@pytest.fixture
def varios(db):
    return Cliente.objects.create(tipo_documento="-", numero_documento="-", razon_social="CLIENTES VARIOS")


@pytest.fixture
def cliente_dni(db):
    return Cliente.objects.create(tipo_documento="1", numero_documento="12345678", razon_social="CLIENTE DE PRUEBA")
