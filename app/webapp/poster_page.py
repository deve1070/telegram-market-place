"""/poster/<slug>: a printable A4 page for a shop's counter, stall or delivery bags: its name, its QR code (it opens
the shop in the bot) and "Scan to order on Telegram" in English and Amharic. No login: the shop's link is public."""

from aiohttp import web

from app.core.db import session_factory
from app.core.utils import esc
from app.i18n import t
from app.models import Shop
from app.services import catalog, poster
from app.webapp.keys import BOT_KEY

PAGE = """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{name}</title><style>
@page {{ size: A4; margin: 12mm }}
body {{ font-family: system-ui, "Noto Sans Ethiopic", sans-serif; margin: 0; color: #111; text-align: center }}
.sheet {{ max-width: 180mm; margin: 0 auto; padding: 10mm 0 }}
h1 {{ font-size: 34pt; margin: 0 0 4mm }} .city {{ font-size: 14pt; color: #555; margin-bottom: 8mm }}
.qr {{ width: 120mm; height: 120mm; display: block; margin: 0 auto }}
.scan {{ font-size: 22pt; font-weight: 700; margin: 8mm 0 2mm }} .scan2 {{ font-size: 18pt; margin: 0 0 6mm }}
.link {{ font-size: 12pt; color: #333; word-break: break-all }}
.tg {{ display: inline-block; background: #229ED9; color: #fff; border-radius: 99px; padding: 2mm 6mm;
       font-size: 12pt; margin-top: 6mm; -webkit-print-color-adjust: exact; print-color-adjust: exact }}
button {{ margin: 6mm auto; font-size: 16px; padding: 12px 24px; border-radius: 10px; border: 0; background: #1d7a5a;
          color: #fff }}
@media print {{ button {{ display: none }} }}
</style></head><body><div class="sheet">
<h1>{name}</h1><div class="city">{city}</div>
{qr}
<div class="scan">{scan_en}</div><div class="scan2">{scan_am}</div>
<div class="link">{link}</div><div class="tg">Telegram</div>
<div><button onclick="print()">{print}</button></div>
</div></body></html>"""


async def show(request: web.Request) -> web.Response:
    async with session_factory() as s:
        shop = await catalog.get_shop_by_slug(s, request.match_info["slug"])
    if shop is None or shop.status != "active":
        raise web.HTTPNotFound()
    link = catalog.shop_link((await request.app[BOT_KEY].me()).username, shop.slug)
    html = PAGE.format(name=esc(shop.name), city=esc(shop.city or ""), qr=poster.qr_svg(link), link=esc(link),
                       scan_en=esc(t("poster_scan", "en")), scan_am=esc(t("poster_scan", "am")),
                       print=esc(t("poster_print", "en")) + " · " + esc(t("poster_print", "am")))
    return web.Response(text=html, content_type="text/html", headers={"Cache-Control": "no-store"})


def register(app: web.Application) -> None:
    app.router.add_get("/poster/{slug}", show)
