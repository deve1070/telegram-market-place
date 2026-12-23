"""Ask the seller: a buyer's questions go to every shop member through the bot, and their answers come back the same
way. One conversation (thread) per buyer and shop. Used by the chat and the Mini App."""

from datetime import datetime, timedelta, timezone

from aiogram import Bot
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.utils import esc
from app.i18n import t
from app.models import Product, Shop, Thread, ThreadMessage, User
from app.services import members

MAX_TEXT = 1000
BUYER_LIMIT = 10  # messages a buyer may send one shop per hour
QUICK = ("avail", "sold", "tomorrow")  # quick answers a member can send with one tap


class Refused(Exception):
    """code: blocked | too_many | empty"""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def _thread(session: AsyncSession, shop_id: int, buyer_id: int) -> Thread:
    th = await session.scalar(select(Thread).where(Thread.shop_id == shop_id, Thread.buyer_id == buyer_id))
    if th is None:
        th = Thread(shop_id=shop_id, buyer_id=buyer_id)
        session.add(th)
        await session.flush()
    return th


def _clean(text: str) -> str:
    text = (text or "").strip()[:MAX_TEXT]
    if not text:
        raise Refused("empty")
    return text


def member_kb(thread: Thread, lang: str):
    b = InlineKeyboardBuilder()
    b.button(text=t("q_btn_reply", lang), callback_data=f"tr:{thread.id}")
    for q in QUICK:
        b.button(text=t(f"q_quick_{q}", lang), callback_data=f"qa:{thread.id}:{q}")
    b.button(text=t("q_btn_block", lang), callback_data=f"tb:{thread.id}")
    b.adjust(1, 3, 1)
    return b.as_markup()


def buyer_kb(thread: Thread, lang: str):
    b = InlineKeyboardBuilder()
    b.button(text=t("q_btn_reply", lang), callback_data=f"tr:{thread.id}")
    return b.as_markup()


async def buyer_writes(bot: Bot, session: AsyncSession, buyer: User, shop: Shop, text: str,
                       product: Product | None = None) -> int:
    """Send a buyer's message to every member of the shop. Returns how many members were reached."""
    text = _clean(text)
    th = await _thread(session, shop.id, buyer.id)
    if th.blocked:
        raise Refused("blocked")
    recent = await session.scalar(
        select(func.count()).select_from(ThreadMessage).where(
            ThreadMessage.thread_id == th.id, ThreadMessage.from_shop.is_(False),
            ThreadMessage.created_at > utcnow() - timedelta(hours=1))
    )
    if recent >= BUYER_LIMIT:
        raise Refused("too_many")
    if product is not None:
        th.product_id = product.id
    th.last_at = utcnow()
    session.add(ThreadMessage(thread_id=th.id, from_shop=False, sender_id=buyer.id, text=text))
    await session.flush()
    about = product or (await session.get(Product, th.product_id) if th.product_id else None)

    async def send(chat_id: int, lang: str):
        head = t("q_from_buyer", lang, name=esc((buyer.name or "").split(" ")[0] or "?"),
                 product=esc(about.title) if about else esc(shop.name))
        await bot.send_message(chat_id, f"{head}\n{esc(text)}", reply_markup=member_kb(th, lang))

    return await members.notify(bot, session, shop.id, send)


async def shop_writes(bot: Bot, session: AsyncSession, member: User, thread: Thread, text: str) -> None:
    """Send a member's answer to the buyer."""
    text = _clean(text)
    thread.last_at = utcnow()
    session.add(ThreadMessage(thread_id=thread.id, from_shop=True, sender_id=member.id, text=text))
    await session.flush()
    buyer = await session.get(User, thread.buyer_id)
    shop = await session.get(Shop, thread.shop_id)
    product = await session.get(Product, thread.product_id) if thread.product_id else None
    lang = buyer.language or "en"
    head = t("q_from_shop", lang, shop=esc(shop.name), product=esc(product.title) if product else "")
    await bot.send_message(buyer.telegram_id, f"{head}\n{esc(text)}", reply_markup=buyer_kb(thread, lang))


async def quick_answer(bot: Bot, session: AsyncSession, member: User, thread: Thread, key: str) -> None:
    """A one-tap answer, written in the buyer's language."""
    buyer = await session.get(User, thread.buyer_id)
    await shop_writes(bot, session, member, thread, t(f"q_quick_text_{key}", buyer.language or "en"))


async def get_thread_for(session: AsyncSession, thread_id: int, user: User) -> tuple[Thread, bool] | None:
    """(thread, is_member) if the user may write in it: its buyer, or a member of its shop."""
    th = await session.get(Thread, thread_id)
    if th is None:
        return None
    if th.buyer_id == user.id:
        return th, False
    if await members.is_member(session, th.shop_id, user.id):
        return th, True
    return None
