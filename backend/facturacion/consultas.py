"""Factiliza API Consulta: autocompletar DNI y RUC (RF-16). El token nunca sale al navegador."""
from django.conf import settings

from .http import ServicioNoDisponible, llamar
from .models import LogIntegracion


class ConsultaInvalida(Exception):
    pass


def validar_dni(dni):
    if not (len(dni) == 8 and dni.isdigit()):
        raise ConsultaInvalida("El DNI debe tener 8 dígitos.")


def validar_ruc(ruc):
    if not (len(ruc) == 11 and ruc.isdigit() and ruc[:2] in ("10", "20")):
        raise ConsultaInvalida("El RUC debe tener 11 dígitos y empezar en 10 o 20.")


def _consultar(ruta, operacion):
    headers = {"Authorization": f"Bearer {settings.FACTILIZA_TOKEN}"}
    status, data = llamar("GET", f"{settings.FACTILIZA_URL}{ruta}", LogIntegracion.Servicio.FACTILIZA_CONSULTA,
                          operacion, headers=headers, reintentos=1)
    if status >= 400 or not data.get("success"):
        raise ConsultaInvalida(data.get("message") or "No se encontró el documento.")
    return data["data"]


def consultar_dni(dni):
    validar_dni(dni)
    d = _consultar(f"/dni/info/{dni}", "dni")
    return {"tipo_documento": "1", "numero_documento": d.get("numero", dni),
            "razon_social": d.get("nombre_completo", ""),
            "direccion": d.get("direccion_completa") or d.get("direccion") or ""}


def consultar_ruc(ruc):
    validar_ruc(ruc)
    d = _consultar(f"/ruc/info/{ruc}", "ruc")
    estado, condicion = d.get("estado", ""), d.get("condicion", "")
    advertencia = ""
    if estado != "ACTIVO" or condicion != "HABIDO":
        advertencia = f"El RUC figura como {estado or '¿?'} / {condicion or '¿?'} en SUNAT."
    return {"tipo_documento": "6", "numero_documento": d.get("numero", ruc),
            "razon_social": d.get("nombre_o_razon_social", ""), "direccion": d.get("direccion_completa", ""),
            "estado": estado, "condicion": condicion, "advertencia": advertencia}


__all__ = ["consultar_dni", "consultar_ruc", "ConsultaInvalida", "ServicioNoDisponible"]
