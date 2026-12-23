"""Messages to past buyers.

Recipients are buyers with at least one delivered order in the shop who haven't stopped its messages
(ShopOptOut), shop members excluded. A message is queued as a Broadcast row. The background loop sends it at
about 20 messages a second, up to SEND_PER_RUN a minute, saving its place in `last_user_id` (recipients go in
user id order) so a restart continues where it stopped. Telegram allows about 30 messages a second per bot.
How many a shop may queue in any 7 days comes from its plan (Plan.broadcasts_per_week)."""

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.utils import esc, etb
from app.i18n import t
from app.models import Broadcast, Order, Product, Shop, ShopMember, ShopOptOut, User
from app.services.catalog import product_link
from app.services.entitlements import NotInPlan, effective_plan

log = logging.getLogger(__name__)
TEXT_MAX = 700  # fits a photo caption (1024) with the header and the product line
SEND_PER_RUN = 600
PAUSE = 0.05  # seconds between messages: 20 a second
WEEK = timedelta(days=7)


class Invalid(ValueError):
    """code: text | product | no_recipients"""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _recipients(shop_id: int):
    """Ids of the users this shop may message, as a select (in user id order)."""
    opted_out = select(ShopOptOut.user_id).where(ShopOptOut.shop_id == shop_id)
    members = select(ShopMember.user_id).where(ShopMember.shop_id == shop_id)
    return (
        select(Order.buyer_id)
        .where(Order.shop_id == shop_id, Order.status == "delivered",
               Order.buyer_id.notin_(opted_out), Order.buyer_id.notin_(members))
        .group_by(Order.buyer_id)
        .order_by(Order.buyer_id)
    )


async def count_recipients(session: AsyncSession, shop_id: int) -> int:
    return await session.scalar(select(func.count()).select_from(_recipients(shop_id).subquery())) or 0


async def quota(session: AsyncSession, shop: Shop) -> tuple[int, int]:
    """(messages queued in the last 7 days, the plan's limit)."""
    used = await session.scalar(
        select(func.count()).select_from(Broadcast)
        .where(Broadcast.shop_id == shop.id, Broadcast.created_at >= utcnow() - WEEK)
    ) or 0
    return used, (await effective_plan(session, shop)).broadcasts_per_week


async def create(session: AsyncSession, shop: Shop, user: User, text: str, product_id: int | None = None) -> Broadcast:
    """Queue a message. NotInPlan when the plan's weekly limit is used up (or is 0); Invalid for bad input."""
    text = (text or "").strip()
    if not 1 <= len(text) <= TEXT_MAX:
        raise Invalid("text")
    if product_id is not None:
        p = await session.get(Product, product_id)
        if p is None or p.shop_id != shop.id or p.status != "active":
            raise Invalid("product")
    used, limit = await quota(session, shop)
    if used >= limit:
        raise NotInPlan("broadcasts", await effective_plan(session, shop), limit)
    if not await count_recipients(session, shop.id):
        raise Invalid("no_recipients")
    b = Broadcast(shop_id=shop.id, created_by=user.id, text=text, product_id=product_id)
    session.add(b)
    await session.flush()
    return b


async def recent(session: AsyncSession, shop_id: int, limit: int = 5) -> list[Broadcast]:
    return list((await session.scalars(
        select(Broadcast).where(Broadcast.shop_id == shop_id).order_by(Broadcast.id.desc()).limit(limit)
    )).all())


async def opt_out(session: AsyncSession, shop_id: int, user_id: int) -> None:
    await session.execute(pg_insert(ShopOptOut).values(shop_id=shop_id, user_id=user_id)
                          .on_conflict_do_nothing(index_elements=["shop_id", "user_id"]))


async def opt_in(session: AsyncSession, shop_id: int, user_id: int) -> None:
    await session.execute(ShopOptOut.__table__.delete().where(
        ShopOptOut.shop_id == shop_id, ShopOptOut.user_id == user_id))


# ---------------- what a buyer receives ----------------
def render(shop: Shop, text: str, product: Product | None, lang: str, bot_username: str):
    """(HTML text, photo file id or None, keyboard). Also used for the seller's preview."""
    body = f"📣 <b>{esc(shop.name)}</b>\n\n{esc(text)}"
    rows = []
    photo = None
    if product is not None:
        body += f"\n\n🛍 <b>{esc(product.title)}</b> · {etb(product.price_from)}"
        rows.append([InlineKeyboardButton(text=t("post_buy", lang), url=product_link(bot_username, product.id))])
        photo = product.photos[0].file_id if product.photos else None
    rows.append([InlineKeyboardButton(text=t("bc_open_shop", lang), url=f"https://t.me/{bot_username}?start=shop_{shop.slug}")])
    rows.append([InlineKeyboardButton(text=t("bc_stop", lang), callback_data=f"bcoff:{shop.id}")])
    return body, photo, InlineKeyboardMarkup(inline_keyboard=rows)


async def _send(bot: Bot, chat_id: int, body: str, photo: str | None, kb) -> bool:
    for attempt in (1, 2):
        try:
            if photo:
                await bot.send_photo(chat_id, photo, caption=body, reply_markup=kb)
            else:
                await bot.send_message(chat_id, body, reply_markup=kb)
            return True
        except TelegramRetryAfter as e:  # Telegram asks to slow down: wait as told, then try once more
            if attempt == 2:
                return False
            await asyncio.sleep(e.retry_after)
        except (TelegramForbiddenError, TelegramBadRequest):  # blocked the bot, deleted the account
            return False
    return False


async def run(bot: Bot, session: AsyncSession) -> None:
    """Send queued messages, at most SEND_PER_RUN this run. Commits as it goes so a restart doesn't repeat."""
    budget = SEND_PER_RUN
    username = None
    for b in (await session.scalars(select(Broadcast).where(Broadcast.status == "queued").order_by(Broadcast.id))).all():
        shop = await session.get(Shop, b.shop_id)
        product = await session.get(Product, b.product_id) if b.product_id else None
        if product is not None and product.status != "active":
            product = None  # hidden since: send the text without it
        username = username or (await bot.me()).username
        rows = (await session.execute(
            select(User.id, User.telegram_id, User.language)
            .where(User.id.in_(_recipients(b.shop_id).where(Order.buyer_id > b.last_user_id).limit(budget)))
            .order_by(User.id)
        )).all()
        cache: dict[str, tuple] = {}
        for i, (uid, tg_id, lang) in enumerate(rows):
            lang = lang or "en"
            if lang not in cache:
                cache[lang] = render(shop, b.text, product, lang, username)
            if await _send(bot, tg_id, *cache[lang]):
                b.sent += 1
            else:
                b.failed += 1
            b.last_user_id = uid
            if i % 20 == 19:
                await session.commit()
            await asyncio.sleep(PAUSE)
        budget -= len(rows)
        if budget > 0:  # fewer recipients than asked for: everyone has it
            b.status, b.finished_at = "done", utcnow()
            await session.commit()
            await _report(bot, session, b)
        else:
            await session.commit()
            return


async def _report(bot: Bot, session: AsyncSession, b: Broadcast) -> None:
    creator = await session.get(User, b.created_by)
    try:
        await bot.send_message(creator.telegram_id, t("bc_done", creator.language or "en", sent=b.sent, failed=b.failed))
    except Exception:
        log.warning("could not report broadcast %s", b.id, exc_info=True)
