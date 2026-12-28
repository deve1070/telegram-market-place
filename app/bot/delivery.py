"""The Telegram side of delivery confirmation (docs/dev_plans/delivery_confirmation.md; rules in services/orders.py).

The seller or courier reports a delivery (status handed_over) and the buyer is asked "Did you receive it?". The buyer
confirms or reports a problem; after orders.REMIND_AFTER they are reminded once, and after orders.AUTO_CONFIRM_AFTER
the delivery is confirmed for them. A problem the seller has not resolved after orders.ESCALATE_AFTER is sent to the
admins, who settle it in /disputes. Shared by the chat, the Mini App, the courier page and the background task."""

import logging

from aiogram import Bot
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers import reviews as reviews_h
from app.bot.notify import notify_buyer_status, notify_order_delivered
from app.bot.views import buyer_order_kb, order_text, seller_order_kb
from app.core.config import settings
from app.i18n import t
from app.models import Order, User
from app.services import jobs, members, orders, reviews

log = logging.getLogger(__name__)
BATCH = 50  # orders handled per kind and per background run, so a backlog does not flood Telegram at once


async def _to_buyer(bot: Bot, session: AsyncSession, order: Order, key: str, kb: bool = True) -> None:
    buyer = await session.get(User, order.buyer_id)
    lang = buyer.language or "en"
    try:
        await bot.send_message(buyer.telegram_id, t(key, lang, code=order.code),
                               reply_markup=buyer_order_kb(order, lang) if kb else None)
    except Exception:
        log.warning("could not tell buyer %s about order %s", buyer.telegram_id, order.code, exc_info=True)


async def after_handed_over(bot: Bot, session: AsyncSession, order: Order, by_courier: bool) -> None:
    """The delivery was reported (already committed): the buyer is asked; the shop hears when a courier did it."""
    await notify_buyer_status(bot, session, order)  # handed_over: the question with its Yes / No buttons
    if by_courier:
        async def send(chat_id: int, lang: str):
            await bot.send_message(chat_id, t("courier_handed_shop", lang, code=order.code))

        await members.notify(bot, session, order.shop_id, send)


async def after_confirmed(bot: Bot, session: AsyncSession, order: Order, rate_in_chat: bool = True) -> None:
    """The delivery is settled (already committed): the buyer is told unless they did it, and asked for a rating
    (not when they confirmed in the Mini App, which shows its own rating form); the shop is told (with the invite
    reward and offer that a delivery brings). No rating prompt when the order may not be rated (reviews.can_review)."""
    if order.confirmed_by in ("auto", "admin"):
        await _to_buyer(bot, session, order, f"delivery_{order.confirmed_by}_buyer", kb=False)
    buyer = await session.get(User, order.buyer_id)
    if rate_in_chat and await reviews.can_review(session, order) is None:
        try:
            await bot.send_message(buyer.telegram_id, t("rate_prompt", buyer.language or "en"),
                                   reply_markup=reviews_h.rating_kb(order.id))
        except Exception:
            log.warning("could not ask buyer %s for a rating", buyer.telegram_id, exc_info=True)
    await notify_order_delivered(bot, session, order)


async def after_problem(bot: Bot, session: AsyncSession, order: Order) -> None:
    """The buyer says the order did not arrive (already committed): every shop member gets it with the order's
    buttons (Delivered now, which asks the buyer again, and Cancel order)."""
    items = await orders.get_items(session, order.id)

    async def send(chat_id: int, lang: str):
        await bot.send_message(chat_id, f"{t('problem_seller', lang, code=order.code)}\n{order_text(order, items, lang)}",
                               reply_markup=seller_order_kb(order, lang))

    await members.notify(bot, session, order.shop_id, send)


async def follow_up(bot: Bot, session_factory) -> None:
    """Background, every minute: remind, confirm automatically, and send old problems to the admins."""
    now = jobs.utcnow()
    async with session_factory() as s:
        due = (await s.scalars(select(Order).where(
            Order.status == "handed_over", Order.handed_at <= now - orders.REMIND_AFTER,
            Order.handed_at > now - orders.AUTO_CONFIRM_AFTER, Order.reminded_at.is_(None)).limit(BATCH))).all()
        for o in due:
            o.reminded_at = now
        await s.commit()  # before sending: a crash then loses a reminder instead of repeating it every minute
        for o in due:
            await _to_buyer(bot, s, o, "delivery_reminder")

    async with session_factory() as s:
        due = (await s.scalars(select(Order).where(
            Order.status == "handed_over", Order.handed_at <= now - orders.AUTO_CONFIRM_AFTER)
            .with_for_update(skip_locked=True).limit(BATCH))).all()
        for o in due:
            await orders.confirm(s, o, "auto")
        await s.commit()
        for o in due:
            await after_confirmed(bot, s, o)

    async with session_factory() as s:
        due = (await s.scalars(select(Order).where(
            Order.status == "problem", Order.problem_at <= now - orders.ESCALATE_AFTER,
            Order.escalated_at.is_(None)).limit(BATCH))).all()
        for o in due:
            o.escalated_at = now
        await s.commit()
        for o in due:
            for admin in settings.admin_id_set:
                try:
                    await bot.send_message(admin, f"⚠️ Delivery problem not resolved in {orders.ESCALATE_AFTER.days} "
                                                  f"days: order {o.code}. See /disputes.")
                except Exception:
                    log.warning("could not tell admin %s about order %s", admin, o.code, exc_info=True)
