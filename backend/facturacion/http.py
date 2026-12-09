"""Cliente HTTP común para Nubefact y Factiliza (RNF-04, RNF-08, RNF-09).

- Timeout configurable (15 s por defecto).
- Reintenta errores de conexión y 5xx con espera creciente (1, 2, 4 s). Un timeout no se
  reintenta dentro de la petición del usuario: ya costó 15 s; lo reintenta la tarea programada.
- Guarda request y response en LogIntegracion. Las cabeceras (donde va el token) nunca se guardan.
"""
import time

import httpx
from django.conf import settings

from .models import LogIntegracion


class ServicioNoDisponible(Exception):
    """Timeout, error de red o 5xx: el comprobante queda PENDIENTE_ENVIO."""


def llamar(metodo, url, servicio, operacion, *, headers, json=None, comprobante=None, reintentos=None):
    reintentos = settings.HTTP_REINTENTOS if reintentos is None else reintentos
    intento = 0
    while True:
        inicio = time.monotonic()
        status, cuerpo, error = None, None, None
        try:
            resp = httpx.request(metodo, url, headers=headers, json=json, timeout=settings.HTTP_TIMEOUT_SEGUNDOS)
            status = resp.status_code
            try:
                cuerpo = resp.json()
            except ValueError:
                cuerpo = {"texto": resp.text[:2000]}
        except httpx.TimeoutException:
            error = "timeout"
        except httpx.HTTPError as exc:
            error = f"error de red: {exc.__class__.__name__}"
        LogIntegracion.objects.create(
            servicio=servicio, operacion=operacion, request_json=json,
            response_json=cuerpo if error is None else {"error": error},
            http_status=status, duracion_ms=int((time.monotonic() - inicio) * 1000), comprobante=comprobante,
        )
        reintentable = (error is not None and error != "timeout") or (status is not None and status >= 500)
        if not reintentable and error is None:
            return status, cuerpo
        if not reintentable or intento >= reintentos:
            raise ServicioNoDisponible(error or f"HTTP {status}")
        time.sleep(2 ** intento)
        intento += 1
