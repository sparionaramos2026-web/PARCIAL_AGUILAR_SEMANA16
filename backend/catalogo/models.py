from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q


class Categoria(models.Model):
    nombre = models.CharField(max_length=80, unique=True)

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Marca(models.Model):
    nombre = models.CharField(max_length=80, unique=True)

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Producto(models.Model):
    class Afectacion(models.TextChoices):
        GRAVADO = "10", "Gravado"
        EXONERADO = "20", "Exonerado"
        INAFECTO = "30", "Inafecto"

    codigo = models.CharField(max_length=30, unique=True)
    nombre = models.CharField(max_length=160)
    categoria = models.ForeignKey(Categoria, on_delete=models.PROTECT, related_name="productos")
    marca = models.ForeignKey(Marca, null=True, blank=True, on_delete=models.PROTECT, related_name="productos")
    unidad_base = models.CharField(max_length=20, help_text='Ej.: "unidad", "metro", "kg"')
    unidad_sunat = models.CharField(max_length=5, default="NIU", help_text="NIU, MTR, KGM…")
    tipo_afectacion_igv = models.CharField(max_length=2, choices=Afectacion.choices, default=Afectacion.GRAVADO)
    costo_promedio = models.DecimalField(max_digits=12, decimal_places=4, default=Decimal("0"))
    proveedor_preferido = models.ForeignKey(
        "compras.Proveedor", null=True, blank=True, on_delete=models.SET_NULL, related_name="productos_preferidos"
    )
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return f"{self.codigo} · {self.nombre}"

    @property
    def presentacion_base(self):
        return self.presentaciones.filter(es_base=True).first()


class Presentacion(models.Model):
    producto = models.ForeignKey(Producto, on_delete=models.CASCADE, related_name="presentaciones")
    nombre = models.CharField(max_length=60, help_text='Ej.: "Caja x100"')
    factor = models.DecimalField(max_digits=12, decimal_places=4, help_text="Unidades base que contiene")
    precio_venta = models.DecimalField(max_digits=12, decimal_places=2, help_text="Con IGV")
    es_base = models.BooleanField(default=False)
    es_compra = models.BooleanField(default=False)
    codigo_barras = models.CharField(max_length=40, blank=True)

    class Meta:
        ordering = ["producto", "factor"]
        constraints = [
            models.CheckConstraint(condition=Q(factor__gt=0), name="presentacion_factor_positivo"),
            models.UniqueConstraint(fields=["producto"], condition=Q(es_base=True), name="una_presentacion_base"),
        ]

    def clean(self):
        if self.factor is not None and self.factor <= 0:
            raise ValidationError({"factor": "El factor debe ser mayor que 0."})
        if self.es_base and self.factor != 1:
            raise ValidationError({"factor": "La presentación base debe tener factor 1."})

    def __str__(self):
        return f"{self.producto.nombre} — {self.nombre}"
