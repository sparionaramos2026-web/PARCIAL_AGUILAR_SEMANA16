import base64

import qrcode
import qrcode.image.svg


def qr_svg(texto):
    """SVG del QR (fondo blanco para que se lea también en tema oscuro)."""
    # SvgPathImage dibuja un solo <path> sin prefijos de espacio de nombres, así funciona
    # incrustado en HTML. El fondo blanco lo pone el CSS (.qr).
    img = qrcode.make(texto, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
    return img.to_string(encoding="unicode")


def qr_data_uri(texto):
    if not texto:
        return None
    return "data:image/svg+xml;base64," + base64.b64encode(qr_svg(texto).encode()).decode()
