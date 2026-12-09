import re

from django import forms
from django.db.models import Max

from facturacion.models import Comprobante, Configuracion, Serie


class ConfiguracionForm(forms.ModelForm):
    ultimo_boleta = forms.IntegerField(min_value=0, label="Último número emitido en la serie de boletas")
    ultimo_factura = forms.IntegerField(min_value=0, label="Último número emitido en la serie de facturas")

    class Meta:
        model = Configuracion
        fields = ["nombre_comercial", "razon_social", "ruc", "direccion", "distrito", "provincia", "departamento",
                  "telefono", "email", "proveedor", "serie_boleta", "serie_factura"]
        labels = {"ruc": "RUC", "email": "Correo", "telefono": "Teléfono", "proveedor": "Proveedor de facturación",
                  "serie_boleta": "Serie de boletas", "serie_factura": "Serie de facturas"}
        help_texts = {"serie_boleta": "4 caracteres y empieza con B, por ejemplo B001",
                      "serie_factura": "4 caracteres y empieza con F, por ejemplo F001"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        c = self.instance
        for campo, serie in (("ultimo_boleta", c.serie_boleta), ("ultimo_factura", c.serie_factura)):
            s = Serie.objects.filter(serie=serie).first()
            self.fields[campo].initial = s.correlativo_actual if s else 0

    def clean_ruc(self):
        ruc = self.cleaned_data["ruc"].strip()
        if not re.fullmatch(r"(10|20)\d{9}", ruc):
            raise forms.ValidationError("El RUC tiene 11 dígitos y empieza en 10 o 20.")
        return ruc

    def _serie(self, campo, letra):
        valor = self.cleaned_data[campo].strip().upper()
        if not re.fullmatch(rf"{letra}[A-Z0-9]{{3}}", valor):
            raise forms.ValidationError(f"Use 4 caracteres que empiecen con {letra}, por ejemplo {letra}001.")
        return valor

    def clean_serie_boleta(self):
        return self._serie("serie_boleta", "B")

    def clean_serie_factura(self):
        return self._serie("serie_factura", "F")

    def clean(self):
        datos = super().clean()
        for campo, serie_campo in (("ultimo_boleta", "serie_boleta"), ("ultimo_factura", "serie_factura")):
            serie, ultimo = datos.get(serie_campo), datos.get(campo)
            if serie is None or ultimo is None:
                continue
            usado = Comprobante.objects.filter(serie=serie).aggregate(m=Max("numero"))["m"] or 0
            if ultimo < usado:
                self.add_error(campo, f"La serie {serie} ya tiene emitido el número {usado}; no puede ser menor.")
        return datos

    def save(self, commit=True):
        c = super().save(commit)
        for tipo, serie, ultimo in ((Serie.Tipo.BOLETA, c.serie_boleta, self.cleaned_data["ultimo_boleta"]),
                                    (Serie.Tipo.FACTURA, c.serie_factura, self.cleaned_data["ultimo_factura"])):
            Serie.objects.update_or_create(serie=serie, defaults={"tipo_comprobante": tipo, "correlativo_actual": ultimo})
        return c
