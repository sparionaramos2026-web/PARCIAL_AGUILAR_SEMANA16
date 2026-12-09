from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone


class Proveedor(models.Model):
    ruc = models.CharField(max_length=11, unique=True)
    razon_social = models.CharField(max_length=200)
    direccion = models.CharField(max_length=250, blank=True)
    contacto = models.CharField(max_length=120, blank=True)
    telefono = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)

    class Meta:
        ordering = ["razon_social"]
        verbose_name_plural = "proveedores"

    def __str__(self):
        return self.razon_social


class ProductoProveedor(models.Model):
    proveedor = models.ForeignKey(Proveedor, on_delete=models.CASCADE, related_name="productos")
    producto = models.ForeignKey("catalogo.Producto", on_delete=models.CASCADE, related_name="proveedores")
    presentacion_compra = models.ForeignKey("catalogo.Presentacion", on_delete=models.PROTECT, related_name="+")
    precio_compra = models.DecimalField(max_digits=12, decimal_places=4, help_text="Por presentación de compra, sin IGV")
    dias_entrega = models.PositiveIntegerField(default=2)

    class Meta:
        verbose_name = "producto del proveedor"
        verbose_name_plural = "productos del proveedor"
        constraints = [models.UniqueConstraint(fields=["proveedor", "producto"], name="producto_proveedor_unico")]


class OrdenCompra(models.Model):
    class Estado(models.TextChoices):
        BORRADOR = "BORRADOR", "Borrador"
        ENVIADA = "ENVIADA", "Enviada"
        RECIBIDA = "RECIBIDA", "Recibida"
        ANULADA = "ANULADA", "Anulada"

    codigo = models.CharField(max_length=12, unique=True)
    fecha = models.DateTimeField(default=timezone.now)
    proveedor = models.ForeignKey(Proveedor, on_delete=models.PROTECT, related_name="ordenes")
    almacen = models.ForeignKey("inventario.Almacen", on_delete=models.PROTECT, related_name="ordenes")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.BORRADOR)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    igv = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    total = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    observaciones = models.TextField(blank=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "orden de compra"
        verbose_name_plural = "órdenes de compra"

    def __str__(self):
        return self.codigo


class DetalleOrdenCompra(models.Model):
    orden = models.ForeignKey(OrdenCompra, on_delete=models.CASCADE, related_name="detalles")
    producto = models.ForeignKey("catalogo.Producto", on_delete=models.PROTECT, related_name="+")
    presentacion = models.ForeignKey("catalogo.Presentacion", on_delete=models.PROTECT, related_name="+")
    cantidad = models.DecimalField(max_digits=12, decimal_places=4, help_text="En presentación de compra")
    cantidad_base = models.DecimalField(max_digits=14, decimal_places=4)
    costo_unitario = models.DecimalField(max_digits=12, decimal_places=4, help_text="Por presentación, sin IGV")
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
