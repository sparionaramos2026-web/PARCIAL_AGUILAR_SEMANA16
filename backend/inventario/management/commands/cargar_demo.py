"""Datos semilla para la demo (ficticios). Con --reset borra los datos de negocio antes de cargar."""
import random
from datetime import datetime, time, timedelta
from decimal import Decimal as D

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from catalogo.models import Categoria, Marca, Presentacion, Producto
from compras.models import DetalleOrdenCompra, OrdenCompra, ProductoProveedor, Proveedor
from facturacion.models import Comprobante, LogIntegracion
from inventario import services as inv
from inventario.models import AlertaStock, Almacen, MovimientoKardex, StockAlmacen
from usuarios.models import Usuario
from ventas.models import Cliente, DetalleVenta, Venta
from ventas.services import Linea, registrar_venta

# codigo, nombre, categoria, marca, unidad, sunat, costo base sin IGV, proveedor,
# presentaciones [(nombre, factor, precio con IGV, es_compra)], {almacen: (stock, min, max)}
PRODUCTOS = [
    ("CLA-001", 'Clavo de acero para madera 2"', "Fijaciones", "Acero Andino", "unidad", "NIU", "0.055", 0,
     [("Unidad", 1, "0.10", False), ("Caja x100", 100, "8.00", True)], {"C": (6000, 1000, 8000), "T": (1500, 300, 2000)}),
    ("CLA-002", 'Clavo de acero para madera 3"', "Fijaciones", "Acero Andino", "unidad", "NIU", "0.085", 0,
     [("Unidad", 1, "0.15", False), ("Caja x100", 100, "12.00", True)], {"C": (5000, 800, 6000), "T": (1200, 200, 1500)}),
    ("TOR-001", 'Tornillo autorroscante 1"', "Fijaciones", "Fuerte", "unidad", "NIU", "0.10", 0,
     [("Unidad", 1, "0.20", False), ("Caja x50", 50, "8.50", True)], {"C": (4000, 500, 5000), "T": (1000, 150, 1200)}),
    ("TOR-002", 'Tornillo drywall 1 1/4"', "Fijaciones", "Fuerte", "unidad", "NIU", "0.06", 0,
     [("Unidad", 1, "0.12", False), ("Caja x50", 50, "5.00", True)], {"C": (4000, 500, 5000), "T": (1000, 150, 1200)}),
    ("PER-001", 'Perno hexagonal 3/8" x 2"', "Fijaciones", "Fuerte", "unidad", "NIU", "0.45", 0,
     [("Unidad", 1, "0.80", False), ("Caja x50", 50, "35.00", True)], {"C": (2000, 300, 2500), "T": (500, 100, 600)}),
    ("MAR-001", "Martillo carpintero 16 oz", "Herramientas", "Fuerte", "unidad", "NIU", "16.50", 0,
     [("Unidad", 1, "28.00", True)], {"C": (60, 8, 80), "T": (20, 4, 25)}),
    ("WIN-001", "Wincha de 5 m", "Herramientas", "Fuerte", "unidad", "NIU", "8.20", 0,
     [("Unidad", 1, "15.00", True)], {"C": (80, 10, 100), "T": (25, 5, 30)}),
    ("CAB-001", "Cable THW 14 AWG", "Electricidad", "Conducta", "metro", "MTR", "1.05", 1,
     [("Metro", 1, "1.80", False), ("Rollo x100 m", 100, "160.00", True)], {"C": (3000, 400, 4000), "T": (800, 100, 1000)}),
    ("CAB-002", "Cable THW 12 AWG", "Electricidad", "Conducta", "metro", "MTR", "1.55", 1,
     [("Metro", 1, "2.60", False), ("Rollo x100 m", 100, "235.00", True)], {"C": (3000, 400, 4000), "T": (800, 100, 1000)}),
    ("CIN-001", "Cinta aislante 20 m", "Electricidad", "Conducta", "unidad", "NIU", "1.90", 1,
     [("Unidad", 1, "3.50", False), ("Caja x10", 10, "32.00", True)], {"C": (400, 50, 500), "T": (120, 20, 150)}),
    ("INT-001", "Interruptor simple de empotrar", "Electricidad", "Conducta", "unidad", "NIU", "3.60", 1,
     [("Unidad", 1, "6.50", False), ("Caja x10", 10, "60.00", True)], {"C": (300, 40, 400), "T": (80, 15, 100)}),
    ("TUB-001", 'Tubo PVC agua 1/2" x 5 m', "Gasfitería", "Hidroflux", "unidad", "NIU", "5.80", 1,
     [("Unidad", 1, "9.80", False), ("Paquete x10", 10, "92.00", True)], {"C": (300, 40, 400), "T": (80, 15, 100)}),
    ("COD-001", 'Codo PVC agua 1/2" x 90°', "Gasfitería", "Hidroflux", "unidad", "NIU", "0.45", 1,
     [("Unidad", 1, "0.90", False), ("Bolsa x25", 25, "20.00", True)], {"C": (1500, 200, 2000), "T": (400, 50, 500)}),
    ("CEM-001", "Cemento Portland Tipo I 42.5 kg", "Construcción", "Cementos del Centro", "bolsa", "NIU", "20.50", 2,
     [("Bolsa", 1, "29.50", True)], {"C": (12, 10, 50), "T": (40, 5, 60)}),
    ("YES-001", "Yeso en bolsa 20 kg", "Construcción", "Cementos del Centro", "bolsa", "NIU", "7.20", 2,
     [("Bolsa", 1, "12.00", True)], {"C": (150, 20, 200), "T": (40, 8, 50)}),
    ("FIE-001", 'Fierro corrugado 1/2" x 9 m', "Construcción", "Acero Andino", "varilla", "NIU", "21.00", 2,
     [("Varilla", 1, "32.00", False), ("Paquete x10", 10, "300.00", True)], {"C": (400, 50, 500), "T": (60, 10, 80)}),
    ("ALA-001", "Alambre negro recocido N.° 16", "Construcción", "Acero Andino", "kg", "KGM", "3.70", 2,
     [("Kilo", 1, "6.50", False), ("Rollo x20 kg", 20, "120.00", True)], {"C": (800, 100, 1000), "T": (150, 30, 200)}),
    ("PIN-001", "Pintura látex blanco", "Pinturas", "Pinturas Huanca", "galón", "NIU", "24.00", 2,
     [("Galón", 1, "38.00", False), ("Balde x4 gal", 4, "140.00", True)], {"C": (160, 20, 200), "T": (40, 8, 50)}),
    ("PIN-002", "Esmalte sintético negro", "Pinturas", "Pinturas Huanca", "galón", "NIU", "33.00", 2,
     [("Galón", 1, "52.00", False), ("Balde x4 gal", 4, "195.00", True)], {"C": (120, 15, 150), "T": (30, 6, 40)}),
    ("THI-001", "Thinner acrílico", "Pinturas", "Pinturas Huanca", "galón", "NIU", "13.00", 2,
     [("Galón", 1, "22.00", False), ("Lata x4 gal", 4, "80.00", True)], {"C": (160, 20, 200), "T": (40, 8, 50)}),
    ("LIJ-001", "Lija de agua N.° 100", "Pinturas", "Fuerte", "unidad", "NIU", "0.80", 2,
     [("Unidad", 1, "1.50", False), ("Paquete x50", 50, "65.00", True)], {"C": (1500, 200, 2000), "T": (300, 50, 400)}),
]

PROVEEDORES = [
    ("20481234561", "Distribuidora Andina de Fijaciones S.A.C.", "Av. Ferrocarril 1250, Huancayo", "Rosa Quispe", "964 111 222"),
    ("20481234572", "Electro Centro Huancayo E.I.R.L.", "Jr. Ica 780, Huancayo", "Luis Rojas", "964 333 444"),
    ("20481234583", "Materiales y Acabados del Valle S.A.C.", "Av. Huancavelica 2100, El Tambo", "Carmen Pérez", "964 555 666"),
]

USUARIOS = [("admin", "Administrador", "ADMIN", "admin123"), ("cajero", "Cajero de tienda", "CAJERO", "cajero123"),
            ("almacenero", "Almacenero", "ALMACENERO", "almacen123")]


class Command(BaseCommand):
    help = "Carga los datos de la demo: usuarios, almacenes, proveedores, ~20 productos y 60 días de ventas."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Borra los datos de negocio antes de cargar")

    @transaction.atomic
    def handle(self, *args, reset=False, **opts):
        if reset:
            self.borrar()
        elif Producto.objects.exists():
            self.stdout.write("Ya hay datos. Use resetear_demo para empezar de cero.")
            return
        ahora = timezone.now()
        inicio = ahora - timedelta(days=61)

        almacenes = {"C": Almacen.objects.create(nombre="Almacén Central", direccion="Jr. Loreto 456, Huancayo"),
                     "T": Almacen.objects.create(nombre="Tienda", direccion="Calle Real 1020, Huancayo")}
        usuarios = {}
        for username, nombre, rol, clave in USUARIOS:
            u, _ = Usuario.objects.get_or_create(username=username)
            u.nombre, u.rol, u.first_name = nombre, rol, nombre
            u.is_staff = u.is_superuser = rol == "ADMIN"
            u.almacen_por_defecto = almacenes["C"]
            u.set_password(clave)
            u.save()
            usuarios[rol] = u
        proveedores = [Proveedor.objects.create(ruc=r, razon_social=n, direccion=d, contacto=c, telefono=t,
                                                email=f"ventas{i + 1}@proveedor.example")
                       for i, (r, n, d, c, t) in enumerate(PROVEEDORES)]

        for codigo, nombre, cat, marca, unidad, sunat, costo, prov, pres, stocks in PRODUCTOS:
            producto = Producto.objects.create(
                codigo=codigo, nombre=nombre, categoria=Categoria.objects.get_or_create(nombre=cat)[0],
                marca=Marca.objects.get_or_create(nombre=marca)[0], unidad_base=unidad, unidad_sunat=sunat,
                proveedor_preferido=proveedores[prov])
            compra = None
            for pnombre, factor, precio, es_compra in pres:
                p = Presentacion.objects.create(producto=producto, nombre=pnombre, factor=factor, precio_venta=D(precio),
                                                es_base=factor == 1, es_compra=es_compra)
                compra = p if es_compra else compra
            ProductoProveedor.objects.create(proveedor=proveedores[prov], producto=producto, presentacion_compra=compra,
                                             precio_compra=D(costo) * compra.factor)
            for clave, (cantidad, minimo, maximo) in stocks.items():
                StockAlmacen.objects.create(producto=producto, almacen=almacenes[clave],
                                            stock_minimo=minimo, stock_maximo=maximo)
                inv.entrada(producto, almacenes[clave], D(cantidad), MovimientoKardex.Tipo.ENTRADA_COMPRA,
                            usuarios["ALMACENERO"], costo_unitario=D(costo), documento_tipo="INICIAL",
                            motivo="Inventario inicial", fecha=inicio)

        n = self.historial(almacenes, usuarios["CAJERO"], ahora)
        self.stdout.write(self.style.SUCCESS(
            f"Demo lista: {Producto.objects.count()} productos, {n} ventas históricas. "
            "Cemento en Almacén Central: stock 12, mínimo 10, máximo 50."))
        self.stdout.write("Usuarios: admin/admin123, cajero/cajero123, almacenero/almacen123")

    def historial(self, almacenes, cajero, ahora):
        """60 días de ventas con semilla fija, sin comprobantes ni llamadas externas.
        Nunca baja un producto a su mínimo, y no toca el cemento del Almacén Central."""
        rnd = random.Random(42)
        presentaciones = list(Presentacion.objects.select_related("producto"))
        cliente, _ = Cliente.objects.get_or_create(tipo_documento="-", numero_documento="-",
                                                   defaults={"razon_social": "CLIENTES VARIOS"})
        tz = timezone.get_current_timezone()
        total = 0
        for dias_atras in range(60, 0, -1):
            dia = (ahora - timedelta(days=dias_atras)).astimezone(tz).date()
            for _ in range(rnd.randint(3, 9)):
                almacen = almacenes["C"] if rnd.random() < 0.6 else almacenes["T"]
                fecha = datetime.combine(dia, time(rnd.randint(8, 19), rnd.randint(0, 59)), tz)
                lineas, usados = [], set()
                for p in rnd.sample(presentaciones, rnd.randint(1, 3)):
                    if p.producto_id in usados or (p.producto.codigo == "CEM-001" and almacen == almacenes["C"]):
                        continue
                    cantidad = D(rnd.randint(1, 4) if p.factor == 1 else 1)
                    stock = StockAlmacen.objects.get(producto=p.producto, almacen=almacen)
                    if stock.cantidad - cantidad * p.factor <= stock.stock_minimo:
                        continue
                    usados.add(p.producto_id)
                    lineas.append(Linea(p, cantidad))
                if lineas:
                    registrar_venta(almacen, cliente, lineas, cajero, emitir=False, fecha=fecha)
                    total += 1
        return total

    def borrar(self):
        # Las series no se borran: el correlativo debe seguir para no repetir números ya emitidos.
        for modelo in (LogIntegracion, Comprobante, DetalleVenta, Venta, Cliente, AlertaStock, MovimientoKardex,
                       DetalleOrdenCompra, OrdenCompra, StockAlmacen, ProductoProveedor, Presentacion, Producto,
                       Proveedor, Marca, Categoria):
            modelo.objects.all().delete()
        Usuario.objects.update(almacen_por_defecto=None)
        Almacen.objects.all().delete()
