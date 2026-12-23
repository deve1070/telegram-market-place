"""Channel integration in the chat: linking (the owner adds the bot as a channel admin), posting products, and
importing a product from a post the seller forwards from their channel."""

import logging

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, ChatMemberUpdated, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers import seller as seller_h
from app.core.utils import esc
from app.i18n import t
from app.models import User
from app.services import entitlements
from app.services import catalog, channels, members

router = Router()
log = logging.getLogger(__name__)
POST_LIST = 30  # products offered in the chat's "post to channel" list; the dashboard has all of them


# ---------------- linking ----------------
@router.my_chat_member(F.chat.type == "channel")
async def on_channel_membership(event: ChatMemberUpdated, session: AsyncSession, user: User, lang: str, bot: Bot):
    """Telegram reports who added (or removed) the bot. Added as an admin who may post and edit: link the channel to
    that person's shop. Removed or demoted: unlink it."""
    new = event.new_chat_member
    chat = event.chat
    can_post = new.status == "administrator" and getattr(new, "can_post_messages", False) and getattr(
        new, "can_edit_messages", False)
    if new.status != "administrator":  # removed (left/kicked) or demoted
        ch = await channels.unlink(session, chat.id)
        if ch:
            await _tell_owner(bot, session, ch.shop_id, "channel_unlinked", title=esc(chat.title or ""))
        return
    m = await members.active_membership(session, user.id, owner_only=True)
    if m is None:
        await _try_send(bot, user.telegram_id, t("channel_need_owner", lang, title=esc(chat.title or "")))
        return
    if not can_post:
        await _try_send(bot, user.telegram_id, t("channel_need_rights", lang, title=esc(chat.title or "")))
        return
    await channels.link(session, m.shop, chat.id, chat.title or "", chat.username)
    await _try_send(bot, user.telegram_id, t("channel_linked", lang, title=esc(chat.title or ""), shop=esc(m.shop.name)))


async def _tell_owner(bot: Bot, session: AsyncSession, shop_id: int, key: str, **kw) -> None:
    shop = await catalog.get_shop(session, shop_id)
    owner = await session.get(User, shop.owner_id)
    await _try_send(bot, owner.telegram_id, t(key, owner.language or "en", **kw))


async def _try_send(bot: Bot, chat_id: int, text: str) -> None:
    try:
        await bot.send_message(chat_id, text)
    except Exception:
        log.warning("could not message %s", chat_id, exc_info=True)


# ---------------- posting ----------------
@router.callback_query(F.data == "s:channel")
async def cb_channel_menu(cb: CallbackQuery, session: AsyncSession, user: User, lang: str, bot: Bot):
    m = await members.active_membership(session, user.id)
    if not m:
        return await cb.answer(t("not_active", lang), show_alert=True)
    ch = await channels.get_channel(session, m.shop.id)
    if ch is None:
        await cb.message.answer(t("channel_how_to_link", lang, bot=(await bot.me()).username))
        return await cb.answer()
    products = await catalog.list_products(session, m.shop.id, limit=POST_LIST)
    if not products:
        return await cb.answer(t("no_products", lang), show_alert=True)
    b = InlineKeyboardBuilder()
    for p in products:
        b.button(text=f"📢 {p.title[:40]}", callback_data=f"chpost:{p.id}")
    b.adjust(1)
    await cb.message.answer(t("channel_pick_product", lang, title=esc(ch.title)), reply_markup=b.as_markup())
    await cb.answer()


@router.callback_query(F.data.regexp(r"^chpost:\d+$"))
async def cb_post(cb: CallbackQuery, session: AsyncSession, user: User, lang: str, bot: Bot):
    m = await members.active_membership(session, user.id)
    p = await catalog.get_product(session, int(cb.data.split(":")[1]))
    if not (m and p and p.shop_id == m.shop.id):
        return await cb.answer()
    if p.status != "active":
        return await cb.answer(t("channel_hidden_product", lang), show_alert=True)
    try:
        post, ch = await channels.post_product(bot, session, p)
    except channels.NoChannel:
        await cb.message.answer(t("channel_how_to_link", lang, bot=(await bot.me()).username))
        return await cb.answer()
    except channels.PostFailed:
        return await cb.answer(t("channel_post_failed", lang), show_alert=True)
    except entitlements.NotInPlan as e:
        return await cb.answer(t("plan_posts_full", lang, plan=e.plan.name, n=e.limit), show_alert=True)
    await cb.message.answer(t("channel_posted", lang, title=esc(p.title), url=channels.post_url(ch, post.message_id)))
    await cb.answer()


# ---------------- importing a forwarded channel post ----------------
@router.message(F.photo, F.forward_origin.type == "channel")
async def on_forwarded_post(message: Message, state: FSMContext, session: AsyncSession, user: User, lang: str):
    """A shop member forwards a post from a channel: its photos and caption become a new product, and the usual add
    flow asks only what's missing. An album arrives as several messages; the first starts the import, the rest are
    collected by the add flow's photo step."""
    if await state.get_state() not in (None, seller_h.AddProduct.photo.state):
        return  # in the middle of something else; ignore rather than interrupt it
    m = await members.active_membership(session, user.id)
    if not m:
        return
    if await state.get_state() is None:
        ok, used, limit = await seller_h.plans.can_add_product(session, m.shop)
        if not ok:
            plan = await entitlements.effective_plan(session, m.shop)
            return await message.answer(t("plan_limit", lang, plan=plan.name,
                                          limit=seller_h.plans.limit_label(limit), used=used))
    await seller_h.collect_photo(message, state, lang, imported=True)
