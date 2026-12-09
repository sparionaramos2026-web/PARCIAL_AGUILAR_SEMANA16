"""Nubefact API JSON: siempre POST a la RUTA; la operación va dentro del JSON."""
from django.conf import settings
from django.utils import timezone

from ..http import llamar
from ..models import LogIntegracion
from .base import ResultadoEmision, f2

TIPO = {"01": 1, "03": 2, "07": 3}


class NubefactAdapter:
    servicio = LogIntegracion.Servicio.NUBEFACT

    def _post(self, payload, comprobante, reintentos=None):
        headers = {
            "Authorization": settings.NUBEFACT_AUTH_FORMAT.format(token=settings.NUBEFACT_TOKEN),
            "Content-Type": "application/json",
        }
        return llamar("POST", settings.NUBEFACT_RUTA, self.servicio, payload["operacion"],
                      headers=headers, json=payload, comprobante=comprobante, reintentos=reintentos)

    def payload_emision(self, comprobante):
        venta = comprobante.venta
        cliente = venta.cliente
        tipo_doc = cliente.tipo_documento
        return {
            "operacion": "generar_comprobante",
            "tipo_de_comprobante": TIPO[comprobante.tipo],
            "serie": comprobante.serie,
            "numero": comprobante.numero,
            "sunat_transaction": 1,
            "cliente_tipo_de_documento": tipo_doc if tipo_doc == "-" else int(tipo_doc),
            "cliente_numero_de_documento": cliente.numero_documento,
            "cliente_denominacion": cliente.razon_social,
            "cliente_direccion": cliente.direccion,
            "cliente_email": cliente.email,
            "fecha_de_emision": timezone.localtime(venta.fecha).strftime("%d-%m-%Y"),
            "moneda": 1,
            "porcentaje_de_igv": 18.00,
            "total_gravada": f2(venta.op_gravada),
            "total_inafecta": "",
            "total_exonerada": "",
            "total_igv": f2(venta.igv),
            "total": f2(venta.total),
            "enviar_automaticamente_a_la_sunat": True,
            "enviar_automaticamente_al_cliente": False,
            "observaciones": f"Venta POS - {venta.almacen.nombre}",
            "items": [
                {
                    "unidad_de_medida": d.producto.unidad_sunat,
                    "codigo": d.producto.codigo,
                    "descripcion": f"{d.producto.nombre} ({d.presentacion.nombre})".upper()
                    if not d.presentacion.es_base else d.producto.nombre.upper(),
                    "cantidad": float(d.cantidad.normalize()),
                    "valor_unitario": f2(d.valor_unitario),
                    "precio_unitario": f2(d.precio_unitario),
                    "descuento": "",
                    "subtotal": f2(d.subtotal),
                    "tipo_de_igv": 1,
                    "igv": f2(d.igv),
                    "total": f2(d.total),
                    "anticipo_regularizacion": False,
                }
                for d in venta.detalles.select_related("producto", "presentacion")
            ],
        }

    def emitir(self, comprobante):
        return self._resultado(*self._post(self.payload_emision(comprobante), comprobante))

    def consultar(self, comprobante):
        payload = {"operacion": "consultar_comprobante", "tipo_de_comprobante": TIPO[comprobante.tipo],
                   "serie": comprobante.serie, "numero": comprobante.numero}
        return self._resultado(*self._post(payload, comprobante))

    def anular(self, comprobante, motivo):
        payload = {"operacion": "generar_anulacion", "tipo_de_comprobante": TIPO[comprobante.tipo],
                   "serie": comprobante.serie, "numero": comprobante.numero,
                   "motivo": motivo.upper()[:100], "codigo_unico": ""}
        status, data = self._post(payload, comprobante, reintentos=0)
        if status >= 400 or "errors" in data:
            return ResultadoEmision("RECHAZADO", codigo=str(data.get("codigo", status)),
                                    descripcion=str(data.get("errors", data)), raw=data)
        ticket = data.get("sunat_ticket_numero", "")
        return ResultadoEmision("ANULADO", aceptado=bool(data.get("aceptada_por_sunat")),
                                codigo=str(data.get("sunat_responsecode") or ""),
                                descripcion=f"Baja enviada. Ticket SUNAT: {ticket}".strip(), raw=data)

    @staticmethod
    def _resultado(status, data):
        if status >= 400 or "errors" in data:
            texto = str(data.get("errors", data))
            return ResultadoEmision("RECHAZADO", codigo=str(data.get("codigo", status)), descripcion=texto,
                                    raw=data, ya_existe=str(data.get("codigo")) == "23" or "ya existe" in texto.lower())
        aceptado = bool(data.get("aceptada_por_sunat"))
        codigo = str(data.get("sunat_responsecode") or "")
        if aceptado:
            estado = "ACEPTADO"
        elif codigo and codigo != "0":
            estado = "RECHAZADO"
        else:
            estado = "ENVIADO"  # registrado en Nubefact; SUNAT aún no responde
        descripcion = data.get("sunat_description") or data.get("sunat_soap_error") or ""
        return ResultadoEmision(
            estado, aceptado=aceptado, codigo=codigo, descripcion=descripcion or "",
            hash=data.get("codigo_hash") or "", enlace=data.get("enlace") or "", enlace_pdf=data.get("enlace_del_pdf") or "",
            enlace_xml=data.get("enlace_del_xml") or "", enlace_cdr=data.get("enlace_del_cdr") or "",
            cadena_qr=data.get("cadena_para_codigo_qr") or "", raw=data,
        )
