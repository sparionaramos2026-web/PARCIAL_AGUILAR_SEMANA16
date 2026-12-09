"""Factiliza API Facturación (proveedor alterno). Solo usa los campos de la especificación;
el esquema de Factiliza rechaza campos no definidos."""
from django.conf import settings
from django.utils import timezone

from ..config import config
from ..http import llamar
from ..models import LogIntegracion
from .base import ResultadoEmision, f2


class FactilizaAdapter:
    servicio = LogIntegracion.Servicio.FACTILIZA_FE

    def _headers(self):
        return {"Authorization": f"Bearer {settings.FACTILIZA_FE_TOKEN}", "Content-Type": "application/json"}

    def payload_emision(self, comprobante):
        venta = comprobante.venta
        cliente = venta.cliente
        fecha = timezone.localtime(venta.fecha)
        return {
            "tipo_Operacion": "0101",
            "tipo_Doc": comprobante.tipo,
            "serie": comprobante.serie,
            "correlativo": str(comprobante.numero),
            "tipo_Moneda": "PEN",
            "fecha_Emision": fecha.isoformat(timespec="seconds"),
            "empresa_Ruc": config().ruc,
            "cliente_Tipo_Doc": "0" if cliente.tipo_documento == "-" else cliente.tipo_documento,
            "cliente_Num_Doc": "00000000" if cliente.tipo_documento == "-" else cliente.numero_documento,
            "cliente_Razon_Social": cliente.razon_social,
            "cliente_Direccion": cliente.direccion or "-",
            "monto_Oper_Gravadas": f2(venta.op_gravada),
            "monto_Igv": f2(venta.igv),
            "total_Impuestos": f2(venta.igv),
            "valor_Venta": f2(venta.op_gravada),
            "sub_Total": f2(venta.total),
            "monto_Imp_Venta": f2(venta.total),
            "detalle": [
                {
                    "unidad": d.producto.unidad_sunat,
                    "cantidad": float(d.cantidad.normalize()),
                    "cod_Producto": d.producto.codigo,
                    "descripcion": d.producto.nombre,
                    "monto_Valor_Unitario": f2(d.valor_unitario),
                    "monto_Base_Igv": f2(d.subtotal),
                    "porcentaje_Igv": 18,
                    "igv": f2(d.igv),
                    "tip_Afe_Igv": "10",
                    "total_Impuestos": f2(d.igv),
                    "monto_Precio_Unitario": f2(d.precio_unitario),
                    "monto_Valor_Venta": f2(d.subtotal),
                }
                for d in venta.detalles.select_related("producto")
            ],
            "forma_pago": {"tipo": "Contado", "monto": f2(venta.total), "fecha_Pago": fecha.isoformat(timespec="seconds")},
            "legend": [{"legend_Code": "1000", "legend_Value": comprobante.monto_letras}],
        }

    def emitir(self, comprobante):
        status, data = llamar("POST", f"{settings.FACTILIZA_FE_URL}/invoice/send", self.servicio, "invoice/send",
                              headers=self._headers(), json=self.payload_emision(comprobante), comprobante=comprobante)
        info = data.get("data") or {}
        sunat = info.get("sunatResponse") or {}
        cdr = sunat.get("cdrResponse") or {}
        if status >= 400 or not sunat:
            return ResultadoEmision("RECHAZADO", codigo=str(status), descripcion=str(data.get("message", data)), raw=data)
        aceptado = bool(sunat.get("success")) and str(cdr.get("code", "0")) == "0"
        venta = comprobante.venta
        qr = "|".join([config().ruc, comprobante.tipo, comprobante.serie, str(comprobante.numero),
                       f"{venta.igv:.2f}", f"{venta.total:.2f}", timezone.localtime(venta.fecha).strftime("%Y-%m-%d"),
                       venta.cliente.tipo_documento, venta.cliente.numero_documento, info.get("hash", "")])
        return ResultadoEmision(
            "ACEPTADO" if aceptado else "RECHAZADO", aceptado=aceptado, codigo=str(cdr.get("code", "")),
            descripcion=cdr.get("description") or str(sunat.get("error", "")), hash=info.get("hash", ""),
            cadena_qr=qr, raw=data,
        )

    def consultar(self, comprobante):
        # La especificación no define una consulta de estado en Factiliza: se devuelve lo guardado.
        return ResultadoEmision(comprobante.estado, aceptado=comprobante.aceptada_por_sunat,
                                codigo=comprobante.sunat_codigo, descripcion=comprobante.sunat_descripcion)

    def anular(self, comprobante, motivo):
        return ResultadoEmision("RECHAZADO", descripcion="La anulación con Factiliza no está implementada; use Nubefact.")
