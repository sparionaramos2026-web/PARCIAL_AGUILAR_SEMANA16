"""Indicadores del dashboard (RF-29, RF-30). Solo cuenta ventas REGISTRADAS."""
from collections import defaultdict
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.db.models import Count, DecimalField, ExpressionWrapper, F, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from inventario.models import AlertaStock, MovimientoKardex, StockAlmacen
from ventas.models import DetalleVenta, Venta

CERO = Decimal("0")


def rango(desde=None, hasta=None):
    hoy = timezone.localdate()
    hasta = hasta or hoy
    desde = desde or hasta - timedelta(days=29)
    tz = timezone.get_current_timezone()
    return datetime.combine(desde, time.min, tz), datetime.combine(hasta, time.max, tz), desde, hasta


def _ventas(ini, fin, almacen):
    qs = Venta.objects.filter(estado=Venta.Estado.REGISTRADA, fecha__range=(ini, fin))
    return qs.filter(almacen=almacen) if almacen else qs


def criticos(almacen=None):
    qs = (StockAlmacen.objects.filter(stock_minimo__gt=0, cantidad__lte=F("stock_minimo"))
          .select_related("producto", "almacen").order_by("almacen_id", "producto__nombre"))
    if almacen:
        qs = qs.filter(almacen=almacen)
    abiertas = {(a.producto_id, a.almacen_id): a for a in AlertaStock.objects.filter(
        estado__in=[AlertaStock.Estado.PENDIENTE, AlertaStock.Estado.EN_ORDEN])}
    return [{"stock": s, "alerta": abiertas.get((s.producto_id, s.almacen_id))} for s in qs]


def resumen(desde=None, hasta=None, almacen=None):
    ini, fin, desde, hasta = rango(desde, hasta)
    agg = _ventas(ini, fin, almacen).aggregate(
        ventas=Sum("total"), valor=Sum("op_gravada"), margen=Sum("margen"), n=Count("id"))
    n = agg["n"] or 0
    valor = agg["valor"] or CERO
    margen = agg["margen"] or CERO
    return {
        "desde": desde, "hasta": hasta,
        "ventas": agg["ventas"] or CERO,
        "valor_venta": valor,
        "margen": margen,
        "margen_pct": (margen / valor * 100).quantize(Decimal("0.1")) if valor else CERO,
        "num_ventas": n,
        "ticket_promedio": ((agg["ventas"] or CERO) / n).quantize(Decimal("0.01")) if n else CERO,
        "num_criticos": len(criticos(almacen)),
    }


def ventas_por_dia(desde=None, hasta=None, almacen=None):
    ini, fin, desde, hasta = rango(desde, hasta)
    filas = {r["dia"]: r for r in _ventas(ini, fin, almacen).annotate(dia=TruncDate("fecha"))
             .values("dia").annotate(total=Sum("total"), margen=Sum("margen")).order_by("dia")}
    dias, d = [], desde
    while d <= hasta:
        r = filas.get(d, {})
        dias.append({"dia": d, "total": r.get("total") or CERO, "margen": r.get("margen") or CERO})
        d += timedelta(days=1)
    return dias


def rentabilidad(desde=None, hasta=None, almacen=None):
    """Margen por producto = (valor de venta sin IGV − costo al vender × cantidad base)."""
    ini, fin, *_ = rango(desde, hasta)
    costo = ExpressionWrapper(F("costo_unitario") * F("cantidad_base"), output_field=DecimalField(max_digits=16, decimal_places=4))
    qs = DetalleVenta.objects.filter(venta__estado=Venta.Estado.REGISTRADA, venta__fecha__range=(ini, fin))
    if almacen:
        qs = qs.filter(venta__almacen=almacen)
    filas = (qs.values("producto_id", "producto__codigo", "producto__nombre", "producto__categoria__nombre",
                       "producto__unidad_base")
             .annotate(unidades=Sum("cantidad_base"), valor=Sum("subtotal"), costo=Sum(costo))
             .order_by("-valor"))
    productos, categorias = [], defaultdict(lambda: {"valor": CERO, "margen": CERO})
    for f in filas:
        margen = (f["valor"] - f["costo"]).quantize(Decimal("0.01"))
        pct = (margen / f["valor"] * 100).quantize(Decimal("0.1")) if f["valor"] else CERO
        productos.append({"producto_id": f["producto_id"], "codigo": f["producto__codigo"],
                          "nombre": f["producto__nombre"], "unidad": f["producto__unidad_base"],
                          "categoria": f["producto__categoria__nombre"], "unidades": f["unidades"],
                          "valor": f["valor"], "margen": margen, "margen_pct": pct})
        c = categorias[f["producto__categoria__nombre"]]
        c["valor"] += f["valor"]
        c["margen"] += margen
    por_categoria = [{"categoria": k, "valor": v["valor"], "margen": v["margen"],
                      "margen_pct": (v["margen"] / v["valor"] * 100).quantize(Decimal("0.1")) if v["valor"] else CERO}
                     for k, v in sorted(categorias.items(), key=lambda kv: -kv[1]["margen"])]
    return {"productos": productos, "categorias": por_categoria}


def top_rotacion(desde=None, hasta=None, almacen=None, limite=10):
    """Rotación = unidades vendidas / stock promedio del periodo.
    El stock al inicio y al final del periodo se reconstruye desde el kardex."""
    ini, fin, *_ = rango(desde, hasta)
    vendidos = {p["producto_id"]: p for p in rentabilidad(desde, hasta, almacen)["productos"]}
    if not vendidos:
        return []
    stock_qs = StockAlmacen.objects.filter(producto_id__in=vendidos)
    mov_qs = MovimientoKardex.objects.filter(producto_id__in=vendidos)
    if almacen:
        stock_qs, mov_qs = stock_qs.filter(almacen=almacen), mov_qs.filter(almacen=almacen)
    actual = {r["producto_id"]: r["s"] for r in stock_qs.values("producto_id").annotate(s=Sum("cantidad"))}
    entradas = Q(tipo__in=list(MovimientoKardex.ENTRADAS))

    def neto(desde_fecha):
        return {r["producto_id"]: (r["e"] or CERO) - (r["s"] or CERO) for r in
                mov_qs.filter(fecha__gt=desde_fecha).values("producto_id").annotate(
                    e=Sum("cantidad", filter=entradas), s=Sum("cantidad", filter=~entradas))}

    neto_ini, neto_fin = neto(ini), neto(fin)
    filas = []
    for pid, v in vendidos.items():
        hoy = actual.get(pid, CERO)
        stock_ini = hoy - neto_ini.get(pid, CERO)
        stock_fin = hoy - neto_fin.get(pid, CERO)
        promedio = (stock_ini + stock_fin) / 2
        rot = (v["unidades"] / promedio).quantize(Decimal("0.01")) if promedio > 0 else None
        filas.append({**v, "stock_promedio": promedio.quantize(Decimal("0.01")), "rotacion": rot})
    filas.sort(key=lambda f: (f["rotacion"] is None, -(f["rotacion"] or 0)))
    return filas[:limite]


def periodo_anterior(desde=None, hasta=None):
    """El periodo de igual duración que termina el día antes de `desde`."""
    _, _, desde, hasta = rango(desde, hasta)
    dias = (hasta - desde).days + 1
    return desde - timedelta(days=dias), desde - timedelta(days=1)


def variacion(actual, anterior):
    """% de cambio contra el periodo anterior; None si no hay base para comparar."""
    if not anterior:
        return None
    return ((Decimal(actual) - Decimal(anterior)) / Decimal(anterior) * 100).quantize(Decimal("0.1"))


def ventas_por_hora(desde=None, hasta=None, almacen=None):
    """Venta acumulada por hora del día (hora de Lima): cuándo se llena el mostrador."""
    from django.db.models.functions import ExtractHour
    ini, fin, *_ = rango(desde, hasta)
    filas = {r["hora"]: r for r in _ventas(ini, fin, almacen).annotate(hora=ExtractHour("fecha"))
             .values("hora").annotate(total=Sum("total"), n=Count("id"))}
    if not filas:
        return []
    horas = range(min(min(filas), 8), max(max(filas), 19) + 1)
    return [{"hora": h, "total": filas.get(h, {}).get("total") or CERO, "n": filas.get(h, {}).get("n") or 0} for h in horas]


def ventas_por_almacen(desde=None, hasta=None):
    """Venta y margen de cada almacén en el periodo (ignora el filtro de almacén: es la comparación)."""
    from inventario.models import Almacen
    ini, fin, *_ = rango(desde, hasta)
    agg = {r["almacen_id"]: r for r in _ventas(ini, fin, None).values("almacen_id")
           .annotate(total=Sum("total"), margen=Sum("margen"), n=Count("id"))}
    return [{"almacen": a.nombre, "total": agg.get(a.id, {}).get("total") or CERO,
             "margen": agg.get(a.id, {}).get("margen") or CERO, "n": agg.get(a.id, {}).get("n") or 0}
            for a in Almacen.objects.filter(activo=True)]


def stock_frente_al_minimo(almacen=None, limite=8):
    """Los productos con menos cobertura sobre su mínimo (cantidad / mínimo), del más urgente al menos."""
    qs = StockAlmacen.objects.filter(stock_minimo__gt=0).select_related("producto", "almacen")
    if almacen:
        qs = qs.filter(almacen=almacen)
    filas = sorted(qs, key=lambda s: s.cantidad / s.stock_minimo)[:limite]
    return filas
