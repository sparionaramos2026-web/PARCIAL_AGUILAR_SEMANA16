from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class ResultadoEmision:
    estado: str  # ACEPTADO, ENVIADO, RECHAZADO o ANULADO
    aceptado: bool = False
    codigo: str = ""
    descripcion: str = ""
    hash: str = ""
    enlace: str = ""
    enlace_pdf: str = ""
    enlace_xml: str = ""
    enlace_cdr: str = ""
    cadena_qr: str = ""
    raw: dict = field(default_factory=dict)
    ya_existe: bool = False  # el proveedor ya tiene ese número: hay que consultar, no reenviar


class ProveedorFacturacion(Protocol):
    def emitir(self, comprobante) -> ResultadoEmision: ...
    def consultar(self, comprobante) -> ResultadoEmision: ...
    def anular(self, comprobante, motivo: str) -> ResultadoEmision: ...


def f2(valor):
    """Monto con 2 decimales como número JSON."""
    return float(f"{valor:.2f}")
