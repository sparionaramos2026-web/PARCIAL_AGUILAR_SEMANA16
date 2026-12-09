"""Lee las observaciones (<cbc:Note>) del CDR que devuelve SUNAT vía el proveedor.

Nubefact no las incluye en su respuesta JSON: "ACEPTADA CON OBSERVACIONES" solo dice que existen.
En la cuenta DEMO siempre son "Nubefact DEMO · ESTE DOCUMENTO NO TIENE VALIDEZ LEGAL · WWW.NUBEFACT.COM".
"""
import io
import logging
import re
import zipfile

import httpx
from django.conf import settings

log = logging.getLogger(__name__)
NOTA = re.compile(r"<cbc:Note[^>]*>(.*?)</cbc:Note>", re.S)


def notas_cdr(url):
    """Notas del CDR unidas con ' · '; cadena vacía si no hay o no se pudo leer (no bloquea la venta)."""
    try:
        contenido = httpx.get(url, timeout=settings.HTTP_TIMEOUT_SEGUNDOS, follow_redirects=True).content
        try:
            z = zipfile.ZipFile(io.BytesIO(contenido))
            xml = z.read(z.namelist()[-1]).decode("utf-8", "replace")
        except zipfile.BadZipFile:
            xml = contenido.decode("utf-8", "replace")
    except Exception as exc:  # red caída o archivo raro: la observación es informativa
        log.warning("No se pudo leer el CDR %s: %s", url, exc)
        return ""
    return " · ".join(n.strip() for n in NOTA.findall(xml) if n.strip())
