"""Shop couriers in the chat: the owner's courier list and invite links, the seller's "Find a courier" button, the
courier's offer and task buttons, and /courier (pause offers or leave a shop). Rules: services/dispatch.py and the
courier part of services/members.py; sending and editing offers: app/bot/dispatch.py."""

import logging

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import dispatch as tg
from app.core.utils import esc
from app.i18n import t
from app.models import Shop, User
from app.services import courier, members, orders
from app.services import dispatch as svc

router = Router()
log = logging.getLogger(__name__)


# ---------------- the owner's courier list ----------------
async def _list_view(session: AsyncSession, shop: Shop, lang: str):
    rows = await members.list_couriers(session, shop.id)
    lines = [f"• {esc(u.name)}{'' if c.available else ' ' + t('courier_paused_mark', lang)}" for u, c in rows]
    b = InlineKeyboardBuilder()
    for u, _c in rows:
        b.button(text=t("btn_remove_courier", lang, name=u.name[:30]), callback_data=f"courrm:{u.id}")
    b.button(text=t("btn_invite_courier", lang), callback_data="courinv")
    b.adjust(1)
    body = "\n".join(lines) if lines else t("couriers_none", lang)
    return t("couriers_title", lang, n=len(rows), max=members.MAX_COURIERS, list=body), b.as_markup()


@router.callback_query(F.data == "s:cour")
async def cb_couriers(cb: CallbackQuery, session: AsyncSession, user: User, lang: str):
    m = await members.active_membership(session, user.id, owner_only=True)
    if not m:
        return await cb.answer()
    text, kb = await _list_view(session, m.shop, lang)
    await cb.message.answer(text, reply_markup=kb)
    await cb.answer()


@router.callback_query(F.data == "courinv")
async def cb_courier_invite(cb: CallbackQuery, session: AsyncSession, user: User, lang: str, bot: Bot):
    m = await members.active_membership(session, user.id, owner_only=True)
    if not m:
        return await cb.answer()
    try:
        token = await members.create_invite(session, m.shop, "courier")
    except members.CourierListFull:
        return await cb.answer(t("courier_list_full", lang, n=members.MAX_COURIERS), show_alert=True)
    link = f"https://t.me/{(await bot.me()).username}?start=courier_{token}"
    await cb.message.answer(t("courier_invite_link", lang, link=link,
                              hours=int(members.INVITE_VALID.total_seconds() // 3600)))
    await cb.answer()


@router.callback_query(F.data.startswith("courrm:"))
async def cb_courier_remove(cb: CallbackQuery, session: AsyncSession, user: User, lang: str, bot: Bot):
    m = await members.active_membership(session, user.id, owner_only=True)
    uid = int(cb.data.split(":")[1])
    if not m or not await members.remove_courier(session, m.shop.id, uid):
        return await cb.answer()
    gone = await session.get(User, uid)
    try:
        await bot.send_message(gone.telegram_id, t("courier_removed_you", gone.language or "en", shop=esc(m.shop.name)))
    except Exception:
        log.info("could not tell removed courier %s", gone.telegram_id)
    text, kb = await _list_view(session, m.shop, lang)
    await cb.message.edit_text(text, reply_markup=kb)
    await cb.answer(t("courier_removed", lang))


# ---------------- the seller asks for a courier (owner and staff) ----------------
@router.callback_query(F.data.startswith("cfind:"))
async def cb_find_courier(cb: CallbackQuery, session: AsyncSession, user: User, lang: str, bot: Bot):
    m = await members.active_membership(session, user.id)
    o = await orders.get_order(session, int(cb.data.split(":")[1]))
    if not (m and o and o.shop_id == m.shop.id):
        return await cb.answer()
    if not svc.can_offer(o):
        return await cb.answer(t("find_courier_not_now", lang), show_alert=True)
    n = await tg.send_offers(bot, session, o)
    if not n:
        key = "find_courier_none_free" if await members.list_couriers(session, m.shop.id) else "find_courier_no_list"
        return await cb.answer(t(key, lang), show_alert=True)
    await cb.answer(t("seller_offered", lang, code=o.code, n=n), show_alert=True)


# ---------------- the courier: offers and the task ----------------
@router.callback_query(F.data.startswith("cacc:"))
async def cb_accept(cb: CallbackQuery, session: AsyncSession, user: User, lang: str, bot: Bot):
    try:
        o = await svc.accept(session, int(cb.data.split(":")[1]), user)
    except svc.NotAccepted as e:
        await cb.answer(t("offer_not_" + e.reason, lang), show_alert=True)
        return await cb.message.edit_reply_markup(reply_markup=None)
    await session.commit()  # the assignment holds before anyone is told
    await tg.withdraw_offers(bot, session, o, "offer_taken", keep_user_id=user.id)
    await cb.message.edit_text(await tg.task_text(session, o, lang), reply_markup=tg.task_kb(o, lang))
    if o.lat is not None:
        await bot.send_location(cb.message.chat.id, o.lat, o.lng)
    await cb.answer(t("offer_yours", lang))
    await tg.tell_shop(bot, session, o, "seller_courier_took", name=esc(user.name))


async def _my_task(cb: CallbackQuery, session: AsyncSession, user: User, lang: str):
    o = await svc.assigned_order(session, int(cb.data.split(":")[1]), user)
    if o is None:
        await cb.answer(t("task_closed", lang), show_alert=True)
        await cb.message.edit_reply_markup(reply_markup=None)
    return o


@router.callback_query(F.data.startswith("cpick:"))
async def cb_picked_up(cb: CallbackQuery, session: AsyncSession, user: User, lang: str, bot: Bot):
    o = await _my_task(cb, session, user, lang)
    if o is None:
        return
    if await svc.picked_up(session, o):
        await session.commit()
        await tg.after_status_change(bot, session, o)  # the buyer hears the order is on its way
    await cb.message.edit_reply_markup(reply_markup=tg.task_kb(o, lang))
    await cb.answer(t("task_picked", lang))


@router.callback_query(F.data.startswith("cdone:"))
async def cb_delivered(cb: CallbackQuery, session: AsyncSession, user: User, lang: str, bot: Bot):
    o = await _my_task(cb, session, user, lang)
    if o is None:
        return
    await courier.mark_delivered(session, o)
    await session.commit()
    await cb.message.edit_reply_markup(reply_markup=None)
    await cb.message.answer(t("courier_done", lang, code=o.code))
    await cb.answer()
    await tg.after_delivered(bot, session, o)


@router.callback_query(F.data.startswith("cref:"))
async def cb_refused(cb: CallbackQuery, session: AsyncSession, user: User, lang: str):
    """First tap: ask, because the buyer will have to pay first in this shop from now on."""
    o = await _my_task(cb, session, user, lang)
    if o is None or not orders.can_refuse(o):
        return await cb.answer()
    b = InlineKeyboardBuilder()
    b.button(text=t("btn_refused_yes", lang), callback_data=f"cref!:{o.id}")
    await cb.message.answer(t("courier_refused_ask", lang), reply_markup=b.as_markup())
    await cb.answer()


@router.callback_query(F.data.startswith("cref!:"))
async def cb_refused_yes(cb: CallbackQuery, session: AsyncSession, user: User, lang: str, bot: Bot):
    o = await _my_task(cb, session, user, lang)
    if o is None:
        return
    if not await courier.mark_refused(session, o):
        return await cb.answer(t("task_closed", lang), show_alert=True)
    await session.commit()
    await cb.message.edit_text(t("courier_refused_done", lang, code=o.code))
    await cb.answer()
    await tg.after_refused(bot, session, o)


@router.callback_query(F.data.startswith("crel:"))
async def cb_release(cb: CallbackQuery, session: AsyncSession, user: User, lang: str, bot: Bot):
    o = await _my_task(cb, session, user, lang)
    if o is None:
        return
    if not svc.release(o):
        return await cb.answer(t("task_release_late", lang), show_alert=True)
    n = await tg.send_offers(bot, session, o, skip_user_id=user.id)  # to the other couriers
    await session.commit()
    await cb.message.edit_text(t("task_released", lang, code=o.code))
    await cb.answer()
    await tg.tell_shop(bot, session, o, "seller_courier_released", name=esc(user.name), n=n)


# ---------------- /courier: the courier's own settings ----------------
async def _my_shops_view(session: AsyncSession, user: User, lang: str):
    rows = await members.courier_shops(session, user.id)
    if not rows:
        return t("courier_not_any", lang), None
    b = InlineKeyboardBuilder()
    lines = []
    for shop, c in rows:
        lines.append(f"• {esc(shop.name)}: {t('courier_on' if c.available else 'courier_off', lang)}")
        b.button(text=t("btn_courier_pause" if c.available else "btn_courier_resume", lang, shop=shop.name[:30]),
                 callback_data=f"cpause:{shop.id}")
        b.button(text=t("btn_courier_leave", lang, shop=shop.name[:30]), callback_data=f"cleave:{shop.id}")
    b.adjust(2)
    return t("courier_menu", lang, list="\n".join(lines)), b.as_markup()


@router.message(Command("courier"))
async def cmd_courier(message: Message, session: AsyncSession, user: User, lang: str):
    text, kb = await _my_shops_view(session, user, lang)
    await message.answer(text, reply_markup=kb)


@router.callback_query(F.data.startswith("cpause:"))
async def cb_pause(cb: CallbackQuery, session: AsyncSession, user: User, lang: str):
    c = await members.courier_of(session, int(cb.data.split(":")[1]), user.id)
    if c is None:
        return await cb.answer()
    c.available = not c.available
    text, kb = await _my_shops_view(session, user, lang)
    await cb.message.edit_text(text, reply_markup=kb)
    await cb.answer()


@router.callback_query(F.data.startswith("cleave:"))
async def cb_leave(cb: CallbackQuery, session: AsyncSession, user: User, lang: str, bot: Bot):
    shop = await session.get(Shop, int(cb.data.split(":")[1]))
    if shop is None or not await members.remove_courier(session, shop.id, user.id):
        return await cb.answer()
    owner = await session.get(User, shop.owner_id)
    try:
        await bot.send_message(owner.telegram_id, t("courier_left_owner", owner.language or "en", name=esc(user.name)))
    except Exception:
        log.info("could not tell owner %s that a courier left", owner.telegram_id)
    text, kb = await _my_shops_view(session, user, lang)
    await cb.message.edit_text(text, reply_markup=kb)
    await cb.answer(t("courier_you_left", lang, shop=shop.name))
