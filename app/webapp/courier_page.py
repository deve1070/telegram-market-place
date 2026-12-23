"""The courier's page, /c/<token>: one order, readable on any phone browser without a Telegram login, with a "Mark
delivered" button. Plain HTML, every value escaped. In the shop owner's language."""

from aiohttp import web

from app.bot.handlers import reviews as reviews_h
from app.bot.notify import notify_buyer_status, notify_order_delivered
from app.core.db import session_factory
from app.core.utils import esc, etb
from app.i18n import t
from app.models import Shop, User
from app.services import courier, members, orders
from app.webapp.keys import BOT_KEY

PAGE = """<!doctype html><html lang="{lang}"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>{title}</title><style>
body{{font-family:system-ui,sans-serif;margin:0;padding:16px;background:#faf7f2;color:#1f2328;max-width:560px}}
h1{{font-size:20px;margin:0 0 4px}} .muted{{color:#6b7280;font-size:14px}} .box{{background:#fff;border-radius:12px;
padding:14px;margin:12px 0;border:1px solid #e5e0d8}} .big{{font-size:22px;font-weight:700}} a.btn,button{{display:block;
width:100%;padding:14px;border-radius:12px;border:0;font-size:16px;text-align:center;text-decoration:none;
margin-top:10px;box-sizing:border-box}} .main{{background:#1d7a5a;color:#fff}} .alt{{background:#eef2ef;color:#1d7a5a}}
li{{margin:4px 0}}</style></head><body>{body}</body></html>"""


async def _lang(session, order) -> str:
    shop = await session.get(Shop, order.shop_id)
    owner = await session.get(User, shop.owner_id)
    return (owner.language if owner else None) or "en", shop


def _page(lang: str, title: str, body: str, status: int = 200) -> web.Response:
    return web.Response(text=PAGE.format(lang=lang, title=esc(title), body=body), content_type="text/html",
                        status=status, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


def _gone() -> web.Response:
    body = f"<h1>{esc(t('courier_gone', 'en'))}</h1><p class='muted'>{esc(t('courier_gone', 'am'))}</p>"
    return _page("en", "—", body, 404)


async def show(request: web.Request) -> web.Response:
    async with session_factory() as s:
        o = await courier.order_for(s, request.match_info["token"])
        if o is None:
            return _gone()
        lang, shop = await _lang(s, o)
        items = await orders.get_items(s, o.id)
    lines = "".join(
        f"<li>{esc(i.title)}{' (' + esc(i.variant_label) + ')' if i.variant_label else ''} × {i.qty}</li>" for i in items)
    collect = (t("courier_collect", lang, amount=etb(o.total)) if o.payment_method == "cod" and o.payment_status != "paid"
               else t("courier_paid", lang))
    phone = esc(o.phone)
    refuse = ""
    if orders.can_refuse(o):  # cash on delivery and the buyer turned it down: the courier brings it back
        refuse = (f'<form method="post" action="/c/{esc(request.match_info["token"])}/refused" '
                  f'data-ask="{esc(t("courier_refused_ask", lang))}" onsubmit="return confirm(this.dataset.ask)">'
                  f'<button class="alt" type="submit">{esc(t("courier_refused", lang))}</button></form>')
    map_link = (f'<a class="btn alt" href="https://www.google.com/maps?q={o.lat},{o.lng}" target="_blank" '
                f'rel="noopener">{esc(t("courier_map", lang))}</a>') if o.lat is not None else ""
    body = f"""<h1>{esc(shop.name)}</h1><div class="muted">{esc(t('courier_order', lang, code=o.code))}</div>
<div class="box"><div class="big">{esc(collect)}</div></div>
<div class="box"><b>{esc(t('courier_deliver_to', lang))}</b><div>{esc(o.address_text or '—')}</div>
{f'<div class="muted">{esc(o.delivery_zone)}</div>' if o.delivery_zone else ''}{map_link}
<a class="btn alt" href="tel:{phone}">{esc(t('courier_call', lang))} {phone}</a></div>
<div class="box"><b>{esc(t('courier_items', lang))}</b><ul>{lines}</ul></div>
<form method="post"><button class="main" type="submit">{esc(t('courier_mark_delivered', lang))}</button></form>{refuse}"""
    return _page(lang, shop.name, body)


async def delivered(request: web.Request) -> web.Response:
    bot = request.app[BOT_KEY]
    async with session_factory() as s:
        o = await courier.order_for(s, request.match_info["token"])
        if o is None:
            return _gone()
        lang, shop = await _lang(s, o)
        await courier.mark_delivered(s, o)
        await s.commit()
        await notify_buyer_status(bot, s, o)
        buyer = await s.get(User, o.buyer_id)
        try:
            await bot.send_message(buyer.telegram_id, t("rate_prompt", buyer.language or "en"),
                                   reply_markup=reviews_h.rating_kb(o.id))
        except Exception:
            pass
        await notify_order_delivered(bot, s, o)
    body = f"<h1>✅ {esc(t('courier_done', lang, code=o.code))}</h1><p class='muted'>{esc(shop.name)}</p>"
    return _page(lang, shop.name, body)


async def refused(request: web.Request) -> web.Response:
    bot = request.app[BOT_KEY]
    async with session_factory() as s:
        o = await courier.order_for(s, request.match_info["token"])
        if o is None:
            return _gone()
        lang, shop = await _lang(s, o)
        if not await courier.mark_refused(s, o):
            return _gone()
        await s.commit()
        await notify_buyer_status(bot, s, o)

        async def send(chat_id: int, member_lang: str):
            await bot.send_message(chat_id, t("refused_by_courier", member_lang, code=o.code))

        await members.notify(bot, s, o.shop_id, send)
    body = f"<h1>↩️ {esc(t('courier_refused_done', lang, code=o.code))}</h1><p class='muted'>{esc(shop.name)}</p>"
    return _page(lang, shop.name, body)


def register(app: web.Application) -> None:
    app.router.add_get("/c/{token}", show)
    app.router.add_post("/c/{token}", delivered)
    app.router.add_post("/c/{token}/refused", refused)
