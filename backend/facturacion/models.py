from django.conf import settings
from django.db import models


class Configuracion(models.Model):
    """Datos del emisor y series activas. Una sola fila; se edita en /configuracion/."""
    class ProveedorFE(models.TextChoices):
        NUBEFACT = "nubefact", "Nubefact"
        FACTILIZA = "factiliza", "Factiliza"

    ruc = models.CharField(max_length=11)
    razon_social = models.CharField(max_length=200)
    nombre_comercial = models.CharField(max_length=120)
    direccion = models.CharField(max_length=250)
    departamento = models.CharField(max_length=60, blank=True)
    provincia = models.CharField(max_length=60, blank=True)
    distrito = models.CharField(max_length=60, blank=True)
    telefono = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    serie_boleta = models.CharField(max_length=4)
    serie_factura = models.CharField(max_length=4)
    proveedor = models.CharField(max_length=10, choices=ProveedorFE.choices, default=ProveedorFE.NUBEFACT)

    class Meta:
        verbose_name = verbose_name_plural = "configuración"

    def __str__(self):
        return self.nombre_comercial

    @property
    def ubicacion(self):
        return " - ".join(x for x in (self.distrito, self.provincia, self.departamento) if x)


class Serie(models.Model):
    class Tipo(models.TextChoices):
        FACTURA = "01", "Factura"
        BOLETA = "03", "Boleta"
        NOTA_CREDITO = "07", "Nota de crédito"

    tipo_comprobante = models.CharField(max_length=2, choices=Tipo.choices)
    serie = models.CharField(max_length=4, unique=True)
    correlativo_actual = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"{self.serie} ({self.get_tipo_comprobante_display()}) #{self.correlativo_actual}"


class Comprobante(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE_ENVIO = "PENDIENTE_ENVIO", "Pendiente de envío"
        ENVIADO = "ENVIADO", "Enviado, esperando SUNAT"
        ACEPTADO = "ACEPTADO", "Aceptado"
        RECHAZADO = "RECHAZADO", "Rechazado"
        ANULADO = "ANULADO", "Anulado"

    class Proveedor(models.TextChoices):
        NUBEFACT = "NUBEFACT", "Nubefact"
        FACTILIZA = "FACTILIZA", "Factiliza"

    venta = models.OneToOneField("ventas.Venta", on_delete=models.PROTECT, related_name="comprobante")
    tipo = models.CharField(max_length=2, choices=Serie.Tipo.choices)
    serie = models.CharField(max_length=4)
    numero = models.PositiveIntegerField()
    fecha = models.DateTimeField(auto_now_add=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    proveedor = models.CharField(max_length=10, choices=Proveedor.choices)
    estado = models.CharField(max_length=16, choices=Estado.choices, default=Estado.PENDIENTE_ENVIO)
    aceptada_por_sunat = models.BooleanField(default=False)
    sunat_codigo = models.CharField(max_length=10, blank=True)
    sunat_descripcion = models.TextField(blank=True)
    sunat_observaciones = models.TextField(blank=True, help_text="Notas del CDR cuando SUNAT acepta con observaciones")
    hash = models.CharField(max_length=100, blank=True)
    enlace = models.URLField(max_length=500, blank=True, help_text="Página del comprobante en el proveedor")
    enlace_pdf = models.URLField(max_length=500, blank=True)
    enlace_xml = models.URLField(max_length=500, blank=True)
    enlace_cdr = models.URLField(max_length=500, blank=True)
    cadena_qr = models.TextField(blank=True)
    intentos = models.PositiveIntegerField(default=0)
    monto_letras = models.CharField(max_length=250, blank=True)

    class Meta:
        ordering = ["-fecha"]
        constraints = [models.UniqueConstraint(fields=["tipo", "serie", "numero"], name="comprobante_unico")]

    @property
    def codigo(self):
        return f"{self.serie}-{self.numero:08d}"

    def __str__(self):
        return self.codigo


class LogIntegracion(models.Model):
    class Servicio(models.TextChoices):
        NUBEFACT = "NUBEFACT", "Nubefact"
        FACTILIZA_FE = "FACTILIZA_FE", "Factiliza facturación"
        FACTILIZA_CONSULTA = "FACTILIZA_CONSULTA", "Factiliza consulta"

    servicio = models.CharField(max_length=20, choices=Servicio.choices)
    operacion = models.CharField(max_length=40)
    request_json = models.JSONField(null=True, blank=True)
    response_json = models.JSONField(null=True, blank=True)
    http_status = models.PositiveIntegerField(null=True, blank=True)
    duracion_ms = models.PositiveIntegerField(default=0)
    fecha = models.DateTimeField(auto_now_add=True)
    comprobante = models.ForeignKey(Comprobante, null=True, blank=True, on_delete=models.SET_NULL, related_name="logs")

    class Meta:
        ordering = ["-fecha"]
        verbose_name_plural = "logs de integración"
