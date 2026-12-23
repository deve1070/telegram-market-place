"""The shop's QR code: it opens the shop in the bot (catalog.shop_link). The bot sends it as a picture, and
/poster/<slug> is a printable page with the shop's name, the code and "Scan to order on Telegram"."""

import io

import segno

from app.core.config import settings
from app.models import Shop


def qr_png(link: str) -> bytes:
    """A PNG about 1,000 pixels wide: sharp when printed at A5 or A4."""
    buf = io.BytesIO()
    segno.make(link, error="m").save(buf, kind="png", scale=25, border=2)
    return buf.getvalue()


def qr_svg(link: str) -> str:
    """The code as an inline SVG element that scales to its box (the printable page)."""
    buf = io.BytesIO()
    segno.make(link, error="m").save(buf, kind="svg", border=2, xmldecl=False, svgns=True, omitsize=True,
                                     nl=False, svgclass="qr")
    return buf.getvalue().decode()


def poster_url(shop: Shop) -> str:
    return f"{settings.public_url}/poster/{shop.slug}"
