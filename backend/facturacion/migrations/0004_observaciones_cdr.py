from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("facturacion", "0003_configuracion_y_enlace"),
    ]

    operations = [
        migrations.AddField(
            model_name="comprobante",
            name="sunat_observaciones",
            field=models.TextField(blank=True, help_text="Notas del CDR cuando SUNAT acepta con observaciones"),
        ),
    ]
