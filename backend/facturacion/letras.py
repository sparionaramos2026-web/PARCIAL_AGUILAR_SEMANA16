from decimal import Decimal

from num2words import num2words


def monto_en_letras(total):
    """88.50 -> "SON OCHENTA Y OCHO CON 50/100 SOLES" (RNF-10)."""
    total = Decimal(total).quantize(Decimal("0.01"))
    enteros = int(total)
    centimos = int((total - enteros) * 100)
    palabras = num2words(enteros, lang="es")
    if palabras.endswith("uno"):
        palabras = palabras[:-1]  # "veintiuno soles" -> "veintiun soles"
    return f"SON {palabras.upper()} CON {centimos:02d}/100 SOLES"
