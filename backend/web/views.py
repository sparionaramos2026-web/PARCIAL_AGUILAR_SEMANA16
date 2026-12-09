"""Pantallas con plantillas de Django. La lógica vive en los services de cada app."""
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Prefetch
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.dateparse import parse_date
from django.utils.safestring import mark_safe
from django.views.decorators.http import require_POST

from catalogo.models import Producto
from catalogo.services import stock_en_presentacion
from compras import services as compras
from compras.models import OrdenCompra
from compras.pdf import orden_pdf
from dashboard import services as dash
from facturacion import services as fact
from facturacion.http import ServicioNoDisponible
from facturacion.config import config
from facturacion.models import Comprobante
from facturacion.qr import qr_svg
from inventario.models import AlertaStock, Almacen, StockAlmacen
from inventario.services import cantidad_sugerida
from inventario.views import kardex_csv, kardex_queryset

from .forms import ConfiguracionForm


def paginar(request, objetos, por_pagina, nombre):
    """Página actual, rango con puntos suspensivos y la consulta sin el parámetro de página."""
    pagina = Paginator(objetos, por_pagina).get_page(request.GET.get("pagina"))
    params = request.GET.copy()
    params.pop("pagina", None)
    params.pop("exportar", None)
    return {"pagina": pagina, "query": params.urlencode(), "nombre_items": nombre,
            "rango": list(pagina.paginator.get_elided_page_range(pagina.number, on_each_side=1, on_ends=1))}


def rol(*roles):
    def deco(vista):
        @login_required
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            if not request.user.tiene_rol(*roles):
                raise PermissionDenied
            return vista(request, *args, **kwargs)
        return envoltura
    return deco


@login_required
def inicio(request):
    destino = {"CAJERO": "pos", "ALMACENERO": "alertas"}.get(request.user.rol, "dashboard")
    return redirect("dashboard" if request.user.is_superuser else destino)


@rol("ADMIN", "CAJERO")
def pos(request):
    almacenes = Almacen.objects.filter(activo=True)
    defecto = request.user.almacen_por_defecto_id or (almacenes[0].id if almacenes else None)
    return render(request, "web/pos.html", {"almacenes": almacenes, "almacen_defecto": defecto,
                                            "ve_compras": request.user.tiene_rol("ADMIN", "ALMACENERO")})


@rol("ADMIN")
def dashboard(request):
    desde = parse_date(request.GET.get("desde", "")) or None
    hasta = parse_date(request.GET.get("hasta", "")) or None
    almacen = request.GET.get("almacen") or None
    r = dash.resumen(desde, hasta, almacen)
    antes = dash.resumen(*dash.periodo_anterior(desde, hasta), almacen)
    kpis = [
        ("Ventas con IGV", f"S/ {r['ventas']:,.2f}", dash.variacion(r["ventas"], antes["ventas"]), False),
        (f"Margen bruto · {r['margen_pct']} %", f"S/ {r['margen']:,.2f}", dash.variacion(r["margen"], antes["margen"]), False),
        (f"Ticket promedio · {r['num_ventas']} ventas", f"S/ {r['ticket_promedio']:,.2f}",
         dash.variacion(r["ticket_promedio"], antes["ticket_promedio"]), False),
        ("Productos bajo el mínimo", str(r["num_criticos"]), None, bool(r["num_criticos"])),
    ]
    renta = dash.rentabilidad(desde, hasta, almacen)
    _anchos(renta["categorias"], "margen")
    top_margen = _anchos(sorted(renta["productos"], key=lambda p: -p["margen"])[:10], "margen")
    return render(request, "web/dashboard.html", {
        "r": r, "kpis": kpis, "grafico": grafico_diario(dash.ventas_por_dia(desde, hasta, almacen)),
        "horas": grafico_horas(dash.ventas_por_hora(desde, hasta, almacen)),
        "por_almacen": _anchos(dash.ventas_por_almacen(desde, hasta), "total"),
        "cobertura": grafico_cobertura(dash.stock_frente_al_minimo(almacen, limite=6)),
        "top_margen": top_margen,
        "rotacion": dash.top_rotacion(desde, hasta, almacen), "productos": renta["productos"][:15],
        "categorias": renta["categorias"], "criticos": dash.criticos(almacen),
        "almacenes": Almacen.objects.all(), "almacen_sel": almacen,
    })


def _anchos(filas, campo):
    """Agrega `ancho` (% del mayor) para barras horizontales; en almacenes también el margen dentro."""
    tope = float(max((f[campo] for f in filas), default=0)) or 1
    total = float(sum((f[campo] for f in filas), 0)) or 1
    for f in filas:
        f["ancho"] = f"{max(float(f[campo]), 0) / tope * 100:.1f}"
        f["parte"] = f"{float(f[campo]) / total * 100:.0f}"
        if "margen" in f and campo != "margen" and f[campo]:
            f["ancho_margen"] = f"{min(max(float(f['margen'] / f[campo]) * 100, 0), 100):.1f}"
    return filas


def grafico_horas(horas):
    """Columnas por hora del día; la hora pico lleva el acento."""
    tope = float(max((h["total"] for h in horas), default=0)) or 1
    pico = max(horas, key=lambda h: h["total"]) if horas else None
    return {"pico": pico, "barras": [{**h, "alto": f"{float(h['total']) / tope * 100:.1f}", "pico": h is pico}
                                     for h in horas]}


def grafico_cobertura(stocks):
    """Barra de stock sobre una escala hasta el máximo, con una marca en el mínimo (como el riel de un anaquel)."""
    filas = []
    for s in stocks:
        escala = float(max(s.stock_maximo, s.stock_minimo * 2, s.cantidad)) or 1
        filas.append({"stock": s, "bajo": s.cantidad <= s.stock_minimo,
                      "ancho": f"{float(s.cantidad) / escala * 100:.1f}",
                      "minimo": f"{float(s.stock_minimo) / escala * 100:.1f}"})
    return filas


def grafico_diario(dias):
    """Barras de venta diaria con el margen dentro, escala redondeada y una fecha por semana."""
    tope = float(max((d["total"] for d in dias), default=0))
    paso = _paso_redondo(tope / 4) if tope > 0 else 1
    escala = paso * 4  # paso >= tope / 4, así la barra más alta siempre entra
    mejor = max(dias, key=lambda d: d["total"]) if dias else None
    barras = [{
        "dia": d["dia"], "total": d["total"], "margen": d["margen"],
        "alto": f"{float(d['total']) / escala * 100:.2f}",
        "alto_margen": f"{min(max(float(d['margen'] / d['total']) * 100, 0), 100) if d['total'] else 0:.2f}",
        "mejor": d is mejor and d["total"] > 0,
        "etiqueta": d["dia"].strftime("%d/%m") if i % 7 == 0 else "",
    } for i, d in enumerate(dias)]
    lineas = [{"valor": paso * i, "pos": f"{i * 25}"} for i in range(5)]
    total = sum((d["total"] for d in dias), 0)
    return {"barras": barras, "lineas": lineas, "mejor": mejor, "total": total,
            "promedio": total / len(dias) if dias else 0}


def _paso_redondo(valor):
    """1, 2, 2.5 o 5 por potencia de 10: 237 -> 250."""
    import math
    exp = 10 ** math.floor(math.log10(valor))
    for f in (1, 2, 2.5, 5, 10):
        if valor <= f * exp:
            return int(f * exp) if f * exp >= 1 else f * exp
    return 10 * exp


@rol("ADMIN", "ALMACENERO")
def alertas(request):
    filas = []
    for a in AlertaStock.objects.select_related("producto", "almacen", "orden_compra").exclude(
            estado=AlertaStock.Estado.ATENDIDA):
        stock = StockAlmacen.objects.select_related("producto").get(producto=a.producto, almacen=a.almacen)
        presentacion, sugerida = cantidad_sugerida(stock)
        filas.append({"a": a, "stock": stock, "sugerida": sugerida, "presentacion": presentacion})
    atendidas = AlertaStock.objects.select_related("producto", "almacen", "orden_compra").filter(
        estado=AlertaStock.Estado.ATENDIDA)[:15]
    return render(request, "web/alertas.html", {"filas": filas, "atendidas": atendidas})


@require_POST
@rol("ADMIN", "ALMACENERO", "CAJERO")
def generar_oc(request, pk):
    try:
        orden = compras.generar_oc_desde_alerta(get_object_or_404(AlertaStock, pk=pk), request.user)
    except compras.OrdenInvalida as exc:
        messages.error(request, str(exc))
        return redirect("alertas")
    messages.success(request, f"Orden {orden.codigo} lista con el pedido sugerido.")
    return redirect("compra", pk=orden.pk)


@rol("ADMIN", "ALMACENERO")
def compras_lista(request):
    estado = request.GET.get("estado", "")
    ordenes = OrdenCompra.objects.select_related("proveedor", "almacen")
    if estado:
        ordenes = ordenes.filter(estado=estado)
    return render(request, "web/compras.html", {**paginar(request, ordenes, 25, "órdenes"), "estado": estado,
                                                "estados": OrdenCompra.Estado.choices})


@rol("ADMIN", "ALMACENERO")
def compra(request, pk):
    orden = get_object_or_404(OrdenCompra.objects.select_related("proveedor", "almacen"), pk=pk)
    if request.method == "POST":
        accion = request.POST.get("accion")
        try:
            if accion == "enviar" and request.user.tiene_rol("ADMIN"):
                compras.enviar(orden)
                messages.success(request, f"{orden.codigo} enviada al proveedor.")
            elif accion == "recibir":
                compras.recibir_orden(orden, request.user)
                messages.success(request, f"{orden.codigo} recibida. El stock y el costo promedio se actualizaron.")
            elif accion == "anular":
                compras.anular(orden)
                messages.success(request, f"{orden.codigo} anulada. Sus alertas volvieron a pendiente.")
            elif accion == "cantidades" and orden.estado == OrdenCompra.Estado.BORRADOR:
                _editar_cantidades(orden, request.POST)
                messages.success(request, "Cantidades guardadas.")
        except compras.OrdenInvalida as exc:
            messages.error(request, str(exc))
        return redirect("compra", pk=pk)
    return render(request, "web/compra.html", {"o": orden, "detalles": orden.detalles.select_related(
        "producto", "presentacion"), "puede_enviar": request.user.tiene_rol("ADMIN")})


def _editar_cantidades(orden, datos):
    from decimal import Decimal, InvalidOperation
    for d in orden.detalles.select_related("presentacion"):
        try:
            cantidad = Decimal(datos.get(f"cantidad_{d.pk}", d.cantidad))
        except InvalidOperation:
            continue
        if cantidad <= 0:
            d.delete()
            continue
        d.cantidad = cantidad
        d.cantidad_base = cantidad * d.presentacion.factor
        d.subtotal = (cantidad * d.costo_unitario).quantize(Decimal("0.01"))
        d.save()
    compras.recalcular(orden)


@rol("ADMIN", "ALMACENERO")
def compra_pdf(request, pk):
    orden = get_object_or_404(OrdenCompra, pk=pk)
    resp = HttpResponse(orden_pdf(orden), content_type="application/pdf")
    resp["Content-Disposition"] = f'inline; filename="{orden.codigo}.pdf"'
    return resp


@rol("ADMIN", "ALMACENERO")
def kardex(request):
    qs = kardex_queryset(request.GET).order_by("-fecha", "-id")
    if request.GET.get("exportar"):
        return kardex_csv(qs.order_by("fecha", "id"))
    return render(request, "web/kardex.html", {
        **paginar(request, qs, 50, "movimientos"), "productos": Producto.objects.only("id", "codigo", "nombre"),
        "almacenes": Almacen.objects.all(), "f": request.GET})


@rol("ADMIN", "ALMACENERO")
def productos(request):
    q = request.GET.get("q", "").strip()
    almacenes = list(Almacen.objects.all())
    qs = Producto.objects.select_related("categoria", "marca", "proveedor_preferido").prefetch_related(
        "presentaciones", Prefetch("stocks", queryset=StockAlmacen.objects.all()))
    if q:
        qs = qs.filter(nombre__icontains=q) | qs.filter(codigo__icontains=q)
    filas = []
    for p in qs:
        stocks = {s.almacen_id: s for s in p.stocks.all()}
        mayor = max(p.presentaciones.all(), key=lambda x: x.factor, default=None)
        filas.append({"p": p, "stocks": [(a, stocks.get(a.id), stock_en_presentacion(
            stocks[a.id].cantidad, mayor) if a.id in stocks and mayor else "") for a in almacenes]})
    return render(request, "web/productos.html", {**paginar(request, filas, 25, "productos"), "almacenes": almacenes,
                                                  "q": q, "ve_costos": request.user.tiene_rol("ADMIN")})


@rol("ADMIN", "CAJERO")
def comprobantes(request):
    estado = request.GET.get("estado", "")
    qs = Comprobante.objects.select_related("venta__cliente", "venta__almacen", "venta__usuario")
    if estado:
        qs = qs.filter(estado=estado)
    if request.method == "POST":
        if not request.user.tiene_rol("ADMIN"):
            raise PermissionDenied
        c = get_object_or_404(Comprobante, pk=request.POST.get("id"))
        accion = request.POST.get("accion")
        try:
            if accion == "reenviar":
                c = fact.reenviar(c)
                messages.info(request, f"{c.codigo}: {c.get_estado_display()}. {c.sunat_descripcion}")
            elif accion == "consultar":
                c = fact.consultar_comprobante(c)
                messages.info(request, f"{c.codigo}: {c.get_estado_display()}. {c.sunat_descripcion}"
                              + (f" Observación: {c.sunat_observaciones}" if c.sunat_observaciones else ""))
            elif accion == "anular":
                fact.anular(c, request.POST.get("motivo") or "ANULACION DE LA OPERACION", request.user)
                messages.success(request, f"{c.codigo} anulado; el stock volvió al almacén.")
        except (ValueError, ServicioNoDisponible) as exc:
            messages.error(request, str(exc))
        # Vuelve a abrir el panel del comprobante para ver el resultado de la consulta.
        return redirect(f"{request.get_full_path()}#ver-{c.pk}")
    return render(request, "web/comprobantes.html", {**paginar(request, qs, 25, "comprobantes"), "estado": estado,
                                                     "estados": Comprobante.Estado.choices,
                                                     "es_admin": request.user.tiene_rol("ADMIN")})


UNIDADES_SUNAT = {"NIU": "UNIDAD", "MTR": "METRO", "KGM": "KILOGRAMO", "ZZ": "SERVICIO", "BX": "CAJA"}


@rol("ADMIN", "CAJERO")
def comprobante(request, pk):
    """Representación impresa del comprobante, con todos los datos que exige SUNAT."""
    c = get_object_or_404(Comprobante.objects.select_related("venta__cliente", "venta__almacen", "venta__usuario"), pk=pk)
    venta = c.venta
    detalles = list(venta.detalles.select_related("producto", "presentacion"))
    for d in detalles:
        d.unidad = UNIDADES_SUNAT.get(d.producto.unidad_sunat, d.producto.unidad_sunat)
        d.descripcion = d.producto.nombre if d.presentacion.es_base else f"{d.producto.nombre} ({d.presentacion.nombre})"
    return render(request, "web/comprobante.html", {
        "c": c, "v": venta, "cliente": venta.cliente, "detalles": detalles, "e": config(),
        "qr": mark_safe(qr_svg(c.cadena_qr)) if c.cadena_qr else None,
        "es_factura": c.tipo == "01",
        # Ticket de 80 mm por defecto (impresora térmica del POS); A4 a pedido.
        "formato": "a4" if request.GET.get("formato") == "a4" else "ticket",
        "imprimir": request.GET.get("imprimir") == "1",
    })


@rol("ADMIN")
def configuracion(request):
    form = ConfiguracionForm(request.POST or None, instance=config())
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Configuración guardada. Los próximos comprobantes usarán estos datos y series.")
        return redirect("configuracion")
    return render(request, "web/configuracion.html", {"form": form})
