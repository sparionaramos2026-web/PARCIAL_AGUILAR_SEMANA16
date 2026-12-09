from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone


class Cliente(models.Model):
    class TipoDoc(models.TextChoices):
        DNI = "1", "DNI"
        RUC = "6", "RUC"
        VARIOS = "-", "Varios"

    tipo_documento = models.CharField(max_length=1, choices=TipoDoc.choices)
    numero_documento = models.CharField(max_length=15)
    razon_social = models.CharField(max_length=200)
    direccion = models.CharField(max_length=250, blank=True)
    email = models.EmailField(blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tipo_documento", "numero_documento"], name="cliente_unico")]

    def __str__(self):
        return f"{self.numero_documento} · {self.razon_social}"


class Venta(models.Model):
    class Estado(models.TextChoices):
        REGISTRADA = "REGISTRADA", "Registrada"
        ANULADA = "ANULADA", "Anulada"

    fecha = models.DateTimeField(default=timezone.now, db_index=True)
    cliente = models.ForeignKey(Cliente, on_delete=models.PROTECT, related_name="ventas")
    almacen = models.ForeignKey("inventario.Almacen", on_delete=models.PROTECT, related_name="ventas")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="ventas")
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.REGISTRADA)
    op_gravada = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    igv = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    total = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))
    costo_total = models.DecimalField(max_digits=14, decimal_places=4, default=Decimal("0"))
    margen = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0"))

    class Meta:
        ordering = ["-fecha"]

    def __str__(self):
        return f"Venta {self.pk}"


class DetalleVenta(models.Model):
    venta = models.ForeignKey(Venta, on_delete=models.CASCADE, related_name="detalles")
    producto = models.ForeignKey("catalogo.Producto", on_delete=models.PROTECT, related_name="+")
    presentacion = models.ForeignKey("catalogo.Presentacion", on_delete=models.PROTECT, related_name="+")
    cantidad = models.DecimalField(max_digits=12, decimal_places=4)
    cantidad_base = models.DecimalField(max_digits=14, decimal_places=4)
    precio_unitario = models.DecimalField(max_digits=12, decimal_places=2, help_text="Con IGV")
    valor_unitario = models.DecimalField(max_digits=12, decimal_places=4, help_text="Sin IGV")
    igv = models.DecimalField(max_digits=12, decimal_places=2)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2, help_text="Valor de venta sin IGV")
    total = models.DecimalField(max_digits=12, decimal_places=2)
    costo_unitario = models.DecimalField(max_digits=12, decimal_places=4, help_text="Costo promedio por unidad base al vender")
