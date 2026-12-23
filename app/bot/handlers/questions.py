"""Ask the seller, in the chat: the buyer's question and every reply go through the bot."""

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.utils import esc
from app.i18n import t
from app.models import Shop, User
from app.services import catalog, members, questions

router = Router()


class Ask(StatesGroup):
    question = State()  # a buyer typing a first question about a product
    reply = State()  # anyone typing a reply in a conversation


def _cancel_kb(lang: str):
    b = InlineKeyboardBuilder()
    b.button(text=t("cancel", lang), callback_data="qcancel")
    return b.as_markup()


@router.callback_query(F.data.regexp(r"^ask:\d+$"))
async def cb_ask(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, lang: str):
    p = await catalog.visible_product(session, int(cb.data.split(":")[1]))
    if not p:
        return await cb.answer(t("product_gone", lang), show_alert=True)
    if await members.is_member(session, p.shop_id, user.id):
        return await cb.answer(t("q_own_shop", lang), show_alert=True)
    await state.set_state(Ask.question)
    await state.update_data(product_id=p.id)
    await cb.message.answer(t("q_type_question", lang, product=esc(p.title)), reply_markup=_cancel_kb(lang))
    await cb.answer()


@router.message(Ask.question, F.text)
async def got_question(message: Message, state: FSMContext, session: AsyncSession, user: User, lang: str, bot: Bot):
    d = await state.get_data()
    await state.clear()
    p = await catalog.visible_product(session, d.get("product_id", 0))
    if not p:
        return await message.answer(t("product_gone", lang))
    shop = await session.get(Shop, p.shop_id)
    await _send_as_buyer(message, session, user, lang, bot, shop, p)


async def _send_as_buyer(message, session, user, lang, bot, shop, product=None):
    try:
        await questions.buyer_writes(bot, session, user, shop, message.text, product)
    except questions.Refused as e:
        return await message.answer(t("q_refused_" + e.code, lang))
    await message.answer(t("q_sent_to_shop", lang))


@router.callback_query(F.data.regexp(r"^tr:\d+$"))
async def cb_reply(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, lang: str):
    found = await questions.get_thread_for(session, int(cb.data.split(":")[1]), user)
    if not found:
        return await cb.answer()
    await state.set_state(Ask.reply)
    await state.update_data(thread_id=found[0].id)
    await cb.message.answer(t("q_type_reply", lang), reply_markup=_cancel_kb(lang))
    await cb.answer()


@router.message(Ask.reply, F.text)
async def got_reply(message: Message, state: FSMContext, session: AsyncSession, user: User, lang: str, bot: Bot):
    d = await state.get_data()
    await state.clear()
    found = await questions.get_thread_for(session, d.get("thread_id", 0), user)
    if not found:
        return
    th, is_member = found
    if not is_member:  # the buyer answering the shop
        shop = await session.get(Shop, th.shop_id)
        return await _send_as_buyer(message, session, user, lang, bot, shop)
    try:
        await questions.shop_writes(bot, session, user, th, message.text)
    except questions.Refused as e:
        return await message.answer(t("q_refused_" + e.code, lang))
    except Exception:
        return await message.answer(t("q_buyer_unreachable", lang))
    await message.answer(t("q_sent_to_buyer", lang))


@router.callback_query(F.data.regexp(r"^qa:\d+:(avail|sold|tomorrow)$"))
async def cb_quick(cb: CallbackQuery, session: AsyncSession, user: User, lang: str, bot: Bot):
    _, tid, key = cb.data.split(":")
    found = await questions.get_thread_for(session, int(tid), user)
    if not found or not found[1]:
        return await cb.answer()
    try:
        await questions.quick_answer(bot, session, user, found[0], key)
    except Exception:
        return await cb.answer(t("q_buyer_unreachable", lang), show_alert=True)
    await cb.answer(t("q_sent_to_buyer", lang))


@router.callback_query(F.data.regexp(r"^t(b|u):\d+$"))
async def cb_block(cb: CallbackQuery, session: AsyncSession, user: User, lang: str):
    """tb: block the buyer from asking this shop again; tu: allow them again."""
    found = await questions.get_thread_for(session, int(cb.data.split(":")[1]), user)
    if not found or not found[1]:
        return await cb.answer()
    th = found[0]
    th.blocked = cb.data.startswith("tb:")
    b = InlineKeyboardBuilder()
    b.button(text=t("q_btn_unblock" if th.blocked else "q_btn_block", lang),
             callback_data=f"{'tu' if th.blocked else 'tb'}:{th.id}")
    await cb.message.edit_reply_markup(reply_markup=b.as_markup() if th.blocked else questions.member_kb(th, lang))
    await cb.answer(t("q_blocked" if th.blocked else "q_unblocked", lang), show_alert=True)


@router.callback_query(F.data == "qcancel")
async def cb_cancel(cb: CallbackQuery, state: FSMContext, lang: str):
    if await state.get_state() in (Ask.question.state, Ask.reply.state):
        await state.clear()
        await cb.message.edit_text(t("cancelled", lang))
    await cb.answer()
