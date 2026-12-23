"""Messages to past buyers, from the chat (owner only): see the recipients and the week's quota, write the text,
check the preview, send. Buyers stop (or restart) a shop's messages with the button under each message."""

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.utils import esc
from app.i18n import t
from app.models import Shop, User
from app.services import broadcasts, entitlements, members

router = Router()


class Compose(StatesGroup):
    text = State()


async def _owner_shop(session: AsyncSession, user: User) -> Shop | None:
    m = await members.active_membership(session, user.id, owner_only=True)
    return m.shop if m else None


@router.callback_query(F.data == "s:bcast")
async def cb_start(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, lang: str):
    shop = await _owner_shop(session, user)
    if not shop:
        return await cb.answer(t("owner_only", lang), show_alert=True)
    await cb.answer()
    used, limit = await broadcasts.quota(session, shop)
    n = await broadcasts.count_recipients(session, shop.id)
    text = t("bc_intro", lang, n=n, used=used, limit=limit)
    if limit == 0:
        plan = await entitlements.effective_plan(session, shop)
        return await cb.message.answer(f"{text}\n\n{t('bc_plan', lang, plan=esc(plan.name))}")
    if used >= limit:
        return await cb.message.answer(f"{text}\n\n{t('bc_limit', lang)}")
    if n == 0:
        return await cb.message.answer(f"{text}\n\n{t('bc_none', lang)}")
    await state.set_state(Compose.text)
    await cb.message.answer(f"{text}\n\n{t('bc_ask', lang, max=broadcasts.TEXT_MAX)}\n(/cancel)")


@router.message(Compose.text, F.text)
async def got_text(message: Message, state: FSMContext, session: AsyncSession, user: User, lang: str, bot: Bot):
    shop = await _owner_shop(session, user)
    if not shop:
        await state.clear()
        return
    text = message.text.strip()
    if len(text) > broadcasts.TEXT_MAX:
        return await message.answer(t("bc_too_long", lang, max=broadcasts.TEXT_MAX))
    await state.update_data(bc_text=text)
    body, _photo, kb = broadcasts.render(shop, text, None, lang, (await bot.me()).username)
    await message.answer(t("bc_preview", lang))
    await message.answer(body, reply_markup=kb)
    n = await broadcasts.count_recipients(session, shop.id)
    b = InlineKeyboardBuilder()
    b.button(text=t("bc_send", lang, n=n), callback_data="bcsend")
    b.button(text=t("cancel", lang), callback_data="bccancel")
    b.adjust(1)
    await message.answer(t("bc_confirm", lang, n=n), reply_markup=b.as_markup())


@router.callback_query(Compose.text, F.data == "bcsend")
async def cb_send(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, lang: str):
    shop = await _owner_shop(session, user)
    text = (await state.get_data()).get("bc_text")
    await state.clear()
    if not shop or not text:
        return await cb.answer()
    try:
        await broadcasts.create(session, shop, user, text)
    except entitlements.NotInPlan:
        return await cb.answer(t("bc_limit", lang), show_alert=True)
    except broadcasts.Invalid as e:
        return await cb.answer(t("bc_err_" + e.code, lang, max=broadcasts.TEXT_MAX), show_alert=True)
    await cb.message.edit_text(t("bc_queued", lang))
    await cb.answer()


@router.callback_query(F.data == "bccancel")
async def cb_cancel(cb: CallbackQuery, state: FSMContext, lang: str):
    await state.clear()
    await cb.message.edit_text(t("cancelled", lang))
    await cb.answer()


# ---------------- buyers ----------------
@router.callback_query(F.data.startswith("bcoff:"))
async def cb_stop(cb: CallbackQuery, session: AsyncSession, user: User, lang: str):
    shop = await session.get(Shop, int(cb.data.split(":")[1]))
    if not shop:
        return await cb.answer()
    await broadcasts.opt_out(session, shop.id, user.id)
    b = InlineKeyboardBuilder()
    b.button(text=t("bc_restart", lang), callback_data=f"bcon:{shop.id}")
    await cb.message.answer(t("bc_stopped", lang, shop=esc(shop.name)), reply_markup=b.as_markup())
    await cb.answer()


@router.callback_query(F.data.startswith("bcon:"))
async def cb_restart(cb: CallbackQuery, session: AsyncSession, user: User, lang: str):
    shop = await session.get(Shop, int(cb.data.split(":")[1]))
    if not shop:
        return await cb.answer()
    await broadcasts.opt_in(session, shop.id, user.id)
    await cb.message.edit_text(t("bc_restarted", lang, shop=esc(shop.name)))
    await cb.answer()
