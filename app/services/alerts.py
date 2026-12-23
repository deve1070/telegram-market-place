"""Messages the bot sends on its own, to buyers who asked for them or left something unfinished:
- back in stock: one message per request, once the sold-out variant has stock again;
- cart reminder: one message when a cart hasn't changed for CART_IDLE, unless the buyer switched reminders off.
Sellers can't message buyers in bulk: one shop's spam could get the shared bot restricted by Telegram."""

import logging
from datetime import datetime, timedelta, timezone

from aiogram import Bot
from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import exists, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.utils import esc, etb
from app.i18n import t
from app.models import CartItem, Product, ProductVariant, Shop, StockAlert, User
from app.services.catalog import product_link

log = logging.getLogger(__name__)
CART_IDLE = timedelta(hours=24)
PER_RUN = 50  # messages per background run; Telegram limits how fast a bot may send


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def request_alert(session: AsyncSession, user: User, variant: ProductVariant) -> bool:
    """Remember that the user wants to know when this variant is back. False if it is in stock now."""
    if variant.stock > 0:
        return False
    await session.execute(
        pg_insert(StockAlert).values(user_id=user.id, variant_id=variant.id, created_at=utcnow())
        .on_conflict_do_nothing(index_elements=["user_id", "variant_id"])
    )
    return True


async def send_back_in_stock(bot: Bot, session: AsyncSession) -> int:
    rows = (await session.execute(
        select(StockAlert, ProductVariant, Product, User)
        .join(ProductVariant, ProductVariant.id == StockAlert.variant_id)
        .join(Product, Product.id == ProductVariant.product_id)
        .join(Shop, Shop.id == Product.shop_id)
        .join(User, User.id == StockAlert.user_id)
        .where(ProductVariant.stock > 0, ProductVariant.active.is_(True), Product.status == "active",
               Shop.status == "active")
        .order_by(StockAlert.id)
        .limit(PER_RUN)
    )).all()
    if not rows:
        return 0
    username = (await bot.me()).username
    sent = 0
    for alert, v, p, u in rows:
        lang = u.language or "en"
        name = f"{p.title} ({v.label})" if v.label else p.title
        b = InlineKeyboardBuilder()
        b.button(text=t("add_to_cart", lang), callback_data=f"addv:{v.id}")
        b.button(text=t("btn_view_product", lang), url=product_link(username, p.id))
        b.adjust(1)
        try:
            await bot.send_message(u.telegram_id, t("stock_back", lang, name=esc(name), price=etb(v.price)),
                                   reply_markup=b.as_markup())
            sent += 1
        except TelegramRetryAfter:
            break  # the rest next minute
        except TelegramForbiddenError:
            pass  # the buyer stopped the bot: drop the request
        await session.delete(alert)
    return sent


async def send_cart_reminders(bot: Bot, session: AsyncSession) -> int:
    users = (await session.scalars(
        select(User)
        .where(User.reminders_off.is_(False), User.cart_reminded.is_(False),
               User.cart_updated_at < utcnow() - CART_IDLE,
               exists().where(CartItem.user_id == User.id))
        .order_by(User.cart_updated_at)
        .limit(PER_RUN)
    )).all()
    sent = 0
    for u in users:
        lang = u.language or "en"
        b = InlineKeyboardBuilder()
        b.button(text=t("btn_open_cart", lang), callback_data="showcart")
        b.button(text=t("btn_stop_reminders", lang), callback_data="remoff")
        b.adjust(1)
        try:
            await bot.send_message(u.telegram_id, t("cart_reminder", lang), reply_markup=b.as_markup())
            sent += 1
        except TelegramRetryAfter:
            break
        except TelegramForbiddenError:
            pass
        u.cart_reminded = True  # once per cart change, also when the buyer couldn't be reached
    return sent
