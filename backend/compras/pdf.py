"""PDF de la orden de compra con ReportLab."""
from io import BytesIO

from facturacion.config import config
from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

TINTA = colors.HexColor("#1B2326")
LINEA = colors.HexColor("#CDD3D1")


def orden_pdf(orden):
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            title=orden.codigo)
    st = getSampleStyleSheet()
    p = orden.proveedor
    e = config()
    partes = [
        Paragraph(f"<b>{e.nombre_comercial}</b> — {e.razon_social} — RUC {e.ruc}", st["Normal"]),
        Paragraph(f"{e.direccion} {e.ubicacion}", st["Normal"]),
        Spacer(1, 8 * mm),
        Paragraph(f"Orden de compra {orden.codigo}", st["Title"]),
        Paragraph(f"Fecha: {timezone.localtime(orden.fecha):%d/%m/%Y} · Estado: {orden.get_estado_display()}", st["Normal"]),
        Paragraph(f"Entregar en: {orden.almacen.nombre} {orden.almacen.direccion}", st["Normal"]),
        Spacer(1, 4 * mm),
        Paragraph(f"<b>Proveedor:</b> {p.razon_social} — RUC {p.ruc}", st["Normal"]),
        Paragraph(f"{p.direccion} · Contacto: {p.contacto} {p.telefono} {p.email}", st["Normal"]),
        Spacer(1, 6 * mm),
    ]
    filas = [["Código", "Producto", "Presentación", "Cantidad", "Costo unit.", "Subtotal"]]
    for d in orden.detalles.select_related("producto", "presentacion"):
        filas.append([d.producto.codigo, Paragraph(d.producto.nombre, st["Normal"]), d.presentacion.nombre,
                      f"{d.cantidad.normalize():f}", f"{d.costo_unitario:.2f}", f"{d.subtotal:.2f}"])
    filas += [["", "", "", "", "Subtotal", f"{orden.subtotal:.2f}"],
              ["", "", "", "", "IGV 18 %", f"{orden.igv:.2f}"],
              ["", "", "", "", "Total S/", f"{orden.total:.2f}"]]
    tabla = Table(filas, colWidths=[22 * mm, 62 * mm, 28 * mm, 18 * mm, 22 * mm, 22 * mm], repeatRows=1)
    tabla.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("TEXTCOLOR", (0, 0), (-1, -1), TINTA),
        ("LINEBELOW", (0, 0), (-1, 0), 1, TINTA),
        ("LINEBELOW", (0, 1), (-1, -4), 0.5, LINEA),
        ("ALIGN", (3, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("FONTNAME", (4, -1), (-1, -1), "Helvetica-Bold"),
    ]))
    partes.append(tabla)
    if orden.observaciones:
        partes += [Spacer(1, 6 * mm), Paragraph(f"Observaciones: {orden.observaciones}", st["Normal"])]
    doc.build(partes)
    return buffer.getvalue()
