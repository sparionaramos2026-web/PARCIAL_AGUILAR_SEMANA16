from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import F, Q


class Almacen(models.Model):
    nombre = models.CharField(max_length=80, unique=True)
    direccion = models.CharField(max_length=200, blank=True)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["id"]
        verbose_name_plural = "almacenes"

    def __str__(self):
        return self.nombre


class StockAlmacen(models.Model):
    """Stock en unidad base, una fila por producto y almacén."""
    producto = models.ForeignKey("catalogo.Producto", on_delete=models.CASCADE, related_name="stocks")
    almacen = models.ForeignKey(Almacen, on_delete=models.CASCADE, related_name="stocks")
    cantidad = models.DecimalField(max_digits=14, decimal_places=4, default=Decimal("0"))
    stock_minimo = models.DecimalField(max_digits=14, decimal_places=4, default=Decimal("0"))
    stock_maximo = models.DecimalField(max_digits=14, decimal_places=4, default=Decimal("0"))

    class Meta:
        verbose_name = "stock por almacén"
        verbose_name_plural = "stock por almacén"
        constraints = [
            models.UniqueConstraint(fields=["producto", "almacen"], name="stock_unico_producto_almacen"),
            models.CheckConstraint(condition=Q(cantidad__gte=0), name="stock_no_negativo"),
            models.CheckConstraint(condition=Q(stock_minimo__gte=0), name="stock_minimo_no_negativo"),
            models.CheckConstraint(
                condition=Q(stock_maximo__gt=F("stock_minimo")) | Q(stock_maximo=0, stock_minimo=0),
                name="stock_maximo_mayor_minimo",
            ),
        ]

    @property
    def es_critico(self):
        return self.stock_minimo > 0 and self.cantidad <= self.stock_minimo

    def __str__(self):
        return f"{self.producto.nombre} @ {self.almacen}: {self.cantidad}"


class MovimientoKardex(models.Model):
    class Tipo(models.TextChoices):
        ENTRADA_COMPRA = "ENTRADA_COMPRA", "Entrada por compra"
        SALIDA_VENTA = "SALIDA_VENTA", "Salida por venta"
        TRANSFERENCIA_ENTRADA = "TRANSFERENCIA_ENTRADA", "Transferencia (entrada)"
        TRANSFERENCIA_SALIDA = "TRANSFERENCIA_SALIDA", "Transferencia (salida)"
        AJUSTE_ENTRADA = "AJUSTE_ENTRADA", "Ajuste (entrada)"
        AJUSTE_SALIDA = "AJUSTE_SALIDA", "Ajuste (salida)"
        DEVOLUCION = "DEVOLUCION", "Devolución"

    ENTRADAS = {Tipo.ENTRADA_COMPRA, Tipo.TRANSFERENCIA_ENTRADA, Tipo.AJUSTE_ENTRADA, Tipo.DEVOLUCION}

    fecha = models.DateTimeField(db_index=True)
    producto = models.ForeignKey("catalogo.Producto", on_delete=models.PROTECT, related_name="movimientos")
    almacen = models.ForeignKey(Almacen, on_delete=models.PROTECT, related_name="movimientos")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    tipo = models.CharField(max_length=24, choices=Tipo.choices)
    cantidad = models.DecimalField(max_digits=14, decimal_places=4)
    costo_unitario = models.DecimalField(max_digits=12, decimal_places=4)
    costo_total = models.DecimalField(max_digits=14, decimal_places=4)
    saldo_cantidad = models.DecimalField(max_digits=14, decimal_places=4)
    saldo_costo_promedio = models.DecimalField(max_digits=12, decimal_places=4)
    documento_tipo = models.CharField(max_length=30, blank=True)
    documento_id = models.CharField(max_length=30, blank=True)
    motivo = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["fecha", "id"]
        verbose_name = "movimiento de kardex"
        verbose_name_plural = "kardex"

    @property
    def es_entrada(self):
        return self.tipo in self.ENTRADAS


class AlertaStock(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = "PENDIENTE", "Pendiente"
        EN_ORDEN = "EN_ORDEN", "En orden de compra"
        ATENDIDA = "ATENDIDA", "Atendida"

    fecha = models.DateTimeField(auto_now_add=True)
    producto = models.ForeignKey("catalogo.Producto", on_delete=models.CASCADE, related_name="alertas")
    almacen = models.ForeignKey(Almacen, on_delete=models.CASCADE, related_name="alertas")
    stock_al_alertar = models.DecimalField(max_digits=14, decimal_places=4)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PENDIENTE)
    orden_compra = models.ForeignKey(
        "compras.OrdenCompra", null=True, blank=True, on_delete=models.SET_NULL, related_name="alertas"
    )

    class Meta:
        ordering = ["-fecha"]
        verbose_name_plural = "alertas de stock"
        constraints = [
            # RF-25: una sola alerta abierta por producto y almacén
            models.UniqueConstraint(
                fields=["producto", "almacen"],
                condition=Q(estado__in=["PENDIENTE", "EN_ORDEN"]),
                name="una_alerta_abierta",
            )
        ]
