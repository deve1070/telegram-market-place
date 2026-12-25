"""The Telegram side of courier offers (rules in services/dispatch.py): sending offers, editing them when the order is
taken, cancelled or offered again, the assigned courier's task message, and what happens after a courier delivers or
brings an order back (shared with the courier page /c/<token>)."""

import logging

from aiogram import Bot
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers import reviews as reviews_h
from app.bot.notify import notify_buyer_status, notify_order_delivered
from app.bot.views import order_text
from app.core.config import settings
from app.core.utils import esc, etb
from app.i18n import t
from app.models import Order, Shop, User
from app.services import dispatch as svc
from app.services import members, orders

log = logging.getLogger(__name__)


# ---------------- offers ----------------
def offer_text(order: Order, shop: Shop, facts: svc.OfferFacts, lang: str) -> str:
    if facts.area:
        area = esc(facts.area)
    elif facts.km is not None:
        area = t("offer_area_km", lang, km=facts.km)
    else:
        area = t("offer_area_later", lang)
    collect = t("courier_collect", lang, amount=etb(facts.collect)) if facts.collect is not None else t("courier_paid", lang)
    return t("offer_text", lang, shop=esc(shop.name), code=order.code, pickup=esc(facts.pickup), area=area,
             items=facts.items, fee=etb(facts.fee), collect=collect)


def offer_kb(order: Order, lang: str):
    b = InlineKeyboardBuilder()
    b.button(text=t("btn_offer_accept", lang), callback_data=f"cacc:{order.id}")
    return b.as_markup()


async def withdraw_offers(bot: Bot, session: AsyncSession, order: Order, key: str, keep_user_id: int | None = None):
    """Replace the order's offer messages with `key` (offer_taken, offer_gone, offer_cancelled); the message of
    keep_user_id (the courier who accepted) is left for the caller to edit."""
    for off in await svc.take_offers(session, order.id):
        if off.user_id == keep_user_id:
            continue
        u = await session.get(User, off.user_id)
        try:
            await bot.edit_message_text(t(key, u.language or "en", code=order.code), chat_id=off.chat_id,
                                        message_id=off.message_id)
        except Exception:  # deleted by the courier, or too old to edit
            log.info("could not edit courier offer %s/%s", off.chat_id, off.message_id)


async def send_offers(bot: Bot, session: AsyncSession, order: Order, skip_user_id: int | None = None) -> int:
    """Offer the order to every available courier of its shop except skip_user_id (a courier who just handed it
    back); earlier offers are withdrawn first. Returns how many were reached; the caller commits."""
    await withdraw_offers(bot, session, order, "offer_gone")
    couriers = [u for u in await svc.available_couriers(session, order.shop_id) if u.id != skip_user_id]
    if not couriers:
        return 0
    shop = await session.get(Shop, order.shop_id)
    facts = await svc.offer_facts(session, order)
    reached = 0
    for u in couriers:
        lang = u.language or "en"
        try:
            m = await bot.send_message(u.telegram_id, offer_text(order, shop, facts, lang), reply_markup=offer_kb(order, lang))
        except Exception:
            log.warning("could not send a courier offer to %s", u.telegram_id, exc_info=True)
            continue
        await svc.record_offer(session, order, u, m.chat.id, m.message_id)
        reached += 1
    if reached:
        svc.mark_offered(order)
    return reached


class NoCourier(ValueError):
    """reason: not_now (already has a courier, on its way or closed) | none_free (all couriers paused) |
    no_list (the shop has no couriers)"""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


async def find_courier(bot: Bot, session: AsyncSession, order: Order) -> int:
    """The seller asked for a courier (chat button or dashboard): offer the order now. Returns how many couriers
    were reached, or raises NoCourier. The caller commits."""
    if not svc.can_offer(order):
        raise NoCourier("not_now")
    n = await send_offers(bot, session, order)
    if not n:
        raise NoCourier("none_free" if await members.list_couriers(session, order.shop_id) else "no_list")
    return n


async def remove_courier(bot: Bot, session: AsyncSession, shop: Shop, user_id: int) -> bool:
    """The owner removes a courier (chat or dashboard); the courier is told. False if they weren't on the list."""
    if not await members.remove_courier(session, shop.id, user_id):
        return False
    gone = await session.get(User, user_id)
    try:
        await bot.send_message(gone.telegram_id, t("courier_removed_you", gone.language or "en", shop=esc(shop.name)))
    except Exception:
        log.info("could not tell removed courier %s", gone.telegram_id)
    return True


async def tell_shop(bot: Bot, session: AsyncSession, order: Order, key: str, kb=None, **kw) -> None:
    async def send(chat_id: int, lang: str):
        await bot.send_message(chat_id, t(key, lang, code=order.code, **kw), reply_markup=kb(lang) if kb else None)

    await members.notify(bot, session, order.shop_id, send)


async def after_status_change(bot: Bot, session: AsyncSession, order: Order) -> None:
    """After the seller moved an order on (chat or dashboard): tell the buyer; offer a newly packed order to the
    shop's couriers; withdraw the offers of an order that left the offerable statuses, and tell an assigned courier
    when it was cancelled."""
    await notify_buyer_status(bot, session, order)
    if svc.should_auto_offer(order):
        n = await send_offers(bot, session, order)
        await session.commit()
        if n:
            await tell_shop(bot, session, order, "seller_offered", n=n)
    elif order.status not in svc.OFFERABLE:
        cancelled = order.status == "cancelled"
        await withdraw_offers(bot, session, order, "offer_cancelled" if cancelled else "offer_gone")
        if cancelled and order.courier_id:
            c = await session.get(User, order.courier_id)
            try:
                await bot.send_message(c.telegram_id, t("offer_cancelled", c.language or "en", code=order.code))
            except Exception:
                log.warning("could not tell courier %s about a cancelled order", c.telegram_id, exc_info=True)
        await session.commit()


def no_taker_kb(order: Order, lang: str):
    b = InlineKeyboardBuilder()
    b.button(text=t("btn_offer_again", lang), callback_data=f"cfind:{order.id}")
    if settings.public_url:
        b.button(text=t("btn_courier", lang), callback_data=f"cour:{order.id}")
    b.adjust(1)
    return b.as_markup()


# ---------------- the assigned courier ----------------
def task_kb(order: Order, lang: str):
    b = InlineKeyboardBuilder()
    if order.status in svc.OFFERABLE:
        b.button(text=t("btn_task_picked", lang), callback_data=f"cpick:{order.id}")
    b.button(text=t("btn_task_delivered", lang), callback_data=f"cdone:{order.id}")
    if orders.can_refuse(order):
        b.button(text=t("btn_task_refused", lang), callback_data=f"cref:{order.id}")
    if order.status in svc.RELEASABLE:
        b.button(text=t("btn_task_release", lang), callback_data=f"crel:{order.id}")
    b.adjust(1)
    return b.as_markup()


async def task_text(session: AsyncSession, order: Order, lang: str) -> str:
    shop = await session.get(Shop, order.shop_id)
    items = await orders.get_items(session, order.id)
    unpaid_cod = order.payment_method == "cod" and order.payment_status != "paid"
    collect = t("courier_collect", lang, amount=etb(order.total)) if unpaid_cod else t("courier_paid", lang)
    head = t("task_head", lang, code=order.code, shop=esc(shop.name), pickup=esc(shop.address or shop.city),
             shop_phone=esc(shop.phone))
    return f"{head}\n\n{order_text(order, items, lang)}\n\n💵 <b>{collect}</b>"


# ---------------- after the courier is done (chat buttons and the courier page) ----------------
async def after_delivered(bot: Bot, session: AsyncSession, order: Order) -> None:
    """The courier marked the order delivered (already committed): buyer told and asked for a rating, shop told."""
    await notify_buyer_status(bot, session, order)
    buyer = await session.get(User, order.buyer_id)
    try:
        await bot.send_message(buyer.telegram_id, t("rate_prompt", buyer.language or "en"),
                               reply_markup=reviews_h.rating_kb(order.id))
    except Exception:
        log.warning("could not ask buyer %s for a rating", buyer.telegram_id, exc_info=True)
    await notify_order_delivered(bot, session, order)


async def after_refused(bot: Bot, session: AsyncSession, order: Order) -> None:
    """The courier brought a cash-on-delivery order back (already committed): buyer told, shop told."""
    await notify_buyer_status(bot, session, order)
    await tell_shop(bot, session, order, "refused_by_courier")
