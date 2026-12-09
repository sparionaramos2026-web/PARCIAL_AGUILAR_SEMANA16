from .factiliza import FactilizaAdapter
from .nubefact import NubefactAdapter

ADAPTADORES = {"nubefact": NubefactAdapter, "factiliza": FactilizaAdapter}


def get_proveedor(nombre=None):
    from ..config import config
    return ADAPTADORES[(nombre or config().proveedor).lower()]()
