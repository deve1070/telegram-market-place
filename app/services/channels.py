"""The seller's Telegram channel: linking it, posting products there, keeping those posts current, and turning a
forwarded channel post into a product.

A post is the product's cover photo with a caption and a Buy button that opens the product in the bot. Albums can't
carry buttons, so one photo is posted and the caption says how many there are. Telegram only lets a bot edit its own
messages, so only posts the bot made are kept current."""

import hashlib
import json
import logging
import re
from decimal import Decimal, InvalidOperation

from aiogram import Bot
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.utils import esc, etb
from app.i18n import t
from app.models import ChannelPost, Product, Shop, ShopChannel, User
from app.services import flash_sales, social_proof
from app.services.catalog import product_link
from app.services.entitlements import NotInPlan, effective_plan

log = logging.getLogger(__name__)
CAPTION_MAX = 1024
DESC_MAX = 600  # of the description shown in a post; the full text is one tap away
EDITS_PER_RUN = 20  # Telegram limits how fast a bot may edit messages; the rest wait for the next minute


class NoChannel(Exception):
    pass


class PostFailed(Exception):
    pass


# ---------------- linking ----------------
async def get_channel(session: AsyncSession, shop_id: int) -> ShopChannel | None:
    return await session.scalar(select(ShopChannel).where(ShopChannel.shop_id == shop_id))


async def link(session: AsyncSession, shop: Shop, chat_id: int, title: str, username: str | None) -> ShopChannel:
    """Link the channel to the shop. A shop has one channel; linking another replaces it. A channel belongs to one
    shop; linking it from another shop moves it."""
    for old in (await session.scalars(
        select(ShopChannel).where((ShopChannel.shop_id == shop.id) | (ShopChannel.chat_id == chat_id))
    )).all():
        await _stop_posts(session, old.chat_id)
        await session.delete(old)
    await session.flush()
    ch = ShopChannel(shop_id=shop.id, chat_id=chat_id, title=(title or "")[:128], username=username)
    session.add(ch)
    await session.flush()
    return ch


async def unlink(session: AsyncSession, chat_id: int) -> ShopChannel | None:
    ch = await session.scalar(select(ShopChannel).where(ShopChannel.chat_id == chat_id))
    if ch:
        await _stop_posts(session, chat_id)
        await session.delete(ch)
        await session.flush()
    return ch


async def _stop_posts(session: AsyncSession, chat_id: int) -> None:
    for p in (await session.scalars(
        select(ChannelPost).where(ChannelPost.chat_id == chat_id, ChannelPost.active.is_(True))
    )).all():
        p.active = False


def post_url(ch: ShopChannel, message_id: int) -> str:
    if ch.username:
        return f"https://t.me/{ch.username}/{message_id}"
    return f"https://t.me/c/{str(ch.chat_id).removeprefix('-100')}/{message_id}"  # private: for its members


# ---------------- what a post shows ----------------
def _visible(product: Product, shop: Shop) -> bool:
    return product.status == "active" and shop.status == "active"


def render(product: Product, shop: Shop, lang: str, bot_username: str,
           facts: social_proof.Facts) -> tuple[str, list[tuple[str, str]]]:
    """(HTML caption, [(button text, url)]). Fits a photo caption. `facts`: social_proof.load for this product."""
    title = f"<b>{esc(product.title)}</b>"
    if not _visible(product, shop):
        return f"{title}\n{t('post_gone', lang)}", []
    head = " · ".join(([esc(product.brand)] if product.brand else []) + [t("cond_" + product.condition, lang)])
    in_stock = product.total_stock > 0
    price = (f"<s>{etb(product.compare_from)}</s> " if product.compare_from else "") + etb(product.price_from)
    price = t("price_from", lang, price=price) if product.price_varies else price
    lines = [title, head, f"💰 {price}" if in_stock else t("post_sold_out", lang)]
    ends = flash_sales.label(product, lang) if in_stock else ""
    if ends:
        lines.append(ends)
    lines += social_proof.lines(facts, product, shop, lang)
    if len(product.photos) > 1:
        lines.append(t("post_photos", lang, n=len(product.photos)))
    fixed = "\n".join(lines)
    desc = product.description.strip()
    if desc:
        room = min(DESC_MAX, CAPTION_MAX - len(fixed) - 3)
        cut = desc[:room]
        while cut and len(esc(cut)) > room:  # escaping makes "<", ">", "&" longer
            cut = cut[:-1]
        if cut:
            lines.insert(2, esc(cut.rstrip()) + ("…" if len(cut) < len(desc) else ""))
    button = t("post_buy", lang) if in_stock else t("post_details", lang)
    return "\n".join(lines), [(button, product_link(bot_username, product.id))]


def signature(text: str, buttons: list[tuple[str, str]]) -> str:
    return hashlib.sha1(json.dumps([text, buttons], ensure_ascii=False).encode()).hexdigest()


def markup(buttons: list[tuple[str, str]]) -> InlineKeyboardMarkup | None:
    if not buttons:
        return None
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=x, url=u)] for x, u in buttons])


async def _owner_lang(session: AsyncSession, shop: Shop) -> str:
    owner = await session.get(User, shop.owner_id)
    return (owner.language if owner else None) or "en"


# ---------------- posting ----------------
async def post_product(bot: Bot, session: AsyncSession, product: Product) -> tuple[ChannelPost, ShopChannel]:
    shop = await session.get(Shop, product.shop_id)
    ch = await get_channel(session, shop.id)
    if ch is None:
        raise NoChannel()
    plan = await effective_plan(session, shop)
    last_day = await session.scalar(
        select(func.count()).select_from(ChannelPost).where(
            ChannelPost.shop_id == shop.id,
            ChannelPost.posted_at > datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=24))
    )
    if last_day >= plan.channel_posts_per_day:
        raise NotInPlan("channel_posts", plan, plan.channel_posts_per_day)
    lang = await _owner_lang(session, shop)
    facts = await social_proof.load(session, [product])
    text, buttons = render(product, shop, lang, (await bot.me()).username, facts)
    try:
        if product.photos:
            msg = await bot.send_photo(ch.chat_id, product.photos[0].file_id, caption=text, reply_markup=markup(buttons))
        else:
            msg = await bot.send_message(ch.chat_id, text, reply_markup=markup(buttons))
    except TelegramForbiddenError:
        await unlink(session, ch.chat_id)  # the bot was removed from the channel
        raise NoChannel()
    except TelegramBadRequest as e:
        log.warning("channel post failed for product %s: %s", product.id, e)
        raise PostFailed(str(e))
    post = ChannelPost(shop_id=shop.id, product_id=product.id, chat_id=ch.chat_id, message_id=msg.message_id,
                       has_photo=bool(product.photos), signature=signature(text, buttons))
    session.add(post)
    await session.flush()
    return post, ch


# ---------------- keeping posts current (background loop) ----------------
async def sync_posts(bot: Bot, session: AsyncSession) -> int:
    """Edit every active post whose product now shows something else (stock, price, hidden...). Returns edits made."""
    posts = (await session.scalars(
        select(ChannelPost).where(ChannelPost.active.is_(True)).order_by(ChannelPost.id)
    )).all()
    if not posts:
        return 0
    username = (await bot.me()).username
    edits, langs = 0, {}
    products = {p.id: p for p in (await session.scalars(
        select(Product).where(Product.id.in_({post.product_id for post in posts})))).all()}
    facts = await social_proof.load(session, list(products.values()))
    for post in posts:
        product = products[post.product_id]
        shop = await session.get(Shop, post.shop_id)
        if shop.id not in langs:
            langs[shop.id] = await _owner_lang(session, shop)
        text, buttons = render(product, shop, langs[shop.id], username, facts)
        sig = signature(text, buttons)
        if sig == post.signature:
            continue
        if edits >= EDITS_PER_RUN:
            break
        try:
            if post.has_photo:
                await bot.edit_message_caption(chat_id=post.chat_id, message_id=post.message_id, caption=text,
                                               reply_markup=markup(buttons))
            else:
                await bot.edit_message_text(text=text, chat_id=post.chat_id, message_id=post.message_id,
                                            reply_markup=markup(buttons))
            edits += 1
        except TelegramRetryAfter:
            break  # Telegram asked to slow down: the rest wait for the next run
        except TelegramForbiddenError:
            await unlink(session, post.chat_id)  # removed from the channel; my_chat_member may not have arrived
            continue
        except TelegramBadRequest as e:
            if "not modified" not in str(e).lower():
                log.info("channel post %s can't be edited any more (%s); no longer kept current", post.id, e)
                post.active = False
                continue
        post.signature = sig
    return edits


# ---------------- importing a forwarded post ----------------
# a number: digits, or thousands groups separated by comma, apostrophe or a space (never a line break)
_NUM = r"(\d{1,3}(?:[,' ]\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)"
_PRICE_PATTERNS = (
    re.compile(r"(?:price|ዋጋ|cost)[ \t]*[:：=\-–፡፦]?[ \t]*" + _NUM, re.I),
    re.compile(_NUM + r"[ \t]*(?:etb|birr|br\b|br\.|ብር)", re.I),
)


def find_price(text: str) -> Decimal | None:
    """The first price in a caption: "Price: 1,500", "1500 ETB", "1 500 ብር". None if there is none."""
    for pat in _PRICE_PATTERNS:
        for m in pat.finditer(text or ""):
            raw = re.sub(r"[,'\s]", "", m.group(1))
            try:
                v = Decimal(raw)
            except InvalidOperation:
                continue
            if 0 < v < Decimal("10000000"):
                return v.quantize(Decimal("0.01"))
    return None


def split_caption(text: str) -> tuple[str, str]:
    """(title, description): the first non-empty line, and the rest."""
    lines = [ln.strip() for ln in (text or "").strip().splitlines()]
    while lines and not lines[0]:
        lines.pop(0)
    if not lines:
        return "", ""
    return lines[0][:150], "\n".join(lines[1:]).strip()[:1000]
