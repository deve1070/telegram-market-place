"""The creator's page, /k/<token>: the numbers of their discount code (delivered orders, sales, commission earned,
paid and still owed), the same numbers the shop sees, without a Telegram login. Read-only. In English and the
shop owner's language."""

from aiohttp import web

from app.core.db import session_factory
from app.core.utils import esc, etb
from app.i18n import t
from app.models import Shop, User
from app.services import discounts
from app.webapp.plain_page import page


async def show(request: web.Request) -> web.Response:
    async with session_factory() as s:
        dc = await discounts.by_partner_token(s, request.match_info["token"])
        if dc is None:
            return page("en", "—", f"<h1>{esc(t('partner_gone', 'en'))}</h1>", 404)
        shop = await s.get(Shop, dc.shop_id)
        owner = await s.get(User, shop.owner_id)
        st = await discounts.partner_stats(s, dc)
    lang = (owner.language if owner else None) or "en"
    off = f"{dc.value.normalize():f}%" if dc.kind == "percent" else etb(dc.value)
    rate = f"{dc.commission_percent.normalize():f}%" if dc.commission_percent else "—"
    rows = [("partner_orders", str(st.orders)), ("partner_pending", str(st.pending)), ("partner_sales", etb(st.sales)),
            ("partner_rate", rate), ("partner_earned", etb(st.earned)), ("partner_paid", etb(st.paid))]
    table = "".join(f'<div class="row"><span>{esc(t(k, lang))}</span><b>{esc(v)}</b></div>' for k, v in rows)
    body = f"""<h1>{esc(shop.name)}</h1><div class="muted">{esc(t('partner_for', lang, name=dc.partner))}</div>
<div class="box"><div class="big">{esc(dc.code)}</div><div class="muted">{esc(t('partner_code_off', lang, off=off))}</div></div>
<div class="box">{table}</div>
<div class="box"><div class="row"><span>{esc(t('partner_owed', lang))}</span><span class="big">{esc(etb(st.owed))}</span></div></div>
<p class="muted">{esc(t('partner_note', lang))}</p>"""
    return page(lang, f"{shop.name} · {dc.code}", body)


def register(app: web.Application) -> None:
    app.router.add_get("/k/{token}", show)
