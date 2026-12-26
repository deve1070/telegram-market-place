from aiogram import F, Bot, Router
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers import buyer, seller
from app.bot.keyboards import main_menu
from app.i18n import LANGS, all_t, t
from app.models import User
from app.core.utils import esc
from app.services import catalog, friends, members

router = Router()


def lang_kb():
    b = InlineKeyboardBuilder()
    for code, name in LANGS.items():
        b.button(text=name, callback_data=f"lang:{code}")
    return b.as_markup()


async def apply_payload(message: Message, session: AsyncSession, user: User, lang: str, payload: str | None):
    """Deep links: t.me/<bot>?start=shop_<slug> opens that seller's storefront; p_<id> opens one product;
    staff_<token> joins a shop as staff; courier_<token> joins a shop's courier list."""
    if payload and payload.startswith("p_") and payload[2:].isdigit():
        p = await catalog.visible_product(session, int(payload[2:]))
        if not p:
            return await message.answer(t("product_gone", lang))
        user.current_shop_id = p.shop_id
        await buyer.send_product_card(message, p, lang, session, user)
    elif payload and payload.startswith("shop_"):
        shop = await catalog.get_shop_by_slug(session, payload[5:])
        if shop and shop.status == "active":
            await buyer.open_shop(message, session, user, lang, shop)
    elif payload and payload.startswith("f_"):  # a buyer's invite to a shop: a code for the friend's first order
        try:
            w = await friends.accept(session, payload[2:], user)
        except friends.NotAccepted as e:
            if e.reason not in ("unknown", "off"):
                await message.answer(t("friend_not_" + e.reason, lang))
            if e.shop:  # the shop still opens, without the welcome code
                await buyer.open_shop(message, session, user, lang, e.shop)
            return
        await message.answer(t("friend_welcome", lang, name=esc(w.inviter.name.split(" ")[0] or "?"),
                               shop=esc(w.shop.name), reward=friends.reward_label(w.shop), code=w.code.code,
                               days=friends.CODE_DAYS))
        await buyer.open_shop(message, session, user, lang, w.shop)
    elif payload and payload.startswith("ref_"):  # a seller's invitation to open a shop here
        shop = await catalog.get_shop_by_slug(session, payload[4:])
        if shop and shop.status == "active" and not await members.get_membership(session, user.id):
            user.referred_by_shop_id = shop.id
            await message.answer(t("referral_welcome", lang, shop=esc(shop.name)))
    elif payload and payload.startswith("staff_"):
        try:
            shop = await members.accept_invite(session, payload[6:], user, "staff")
        except members.InviteError as e:
            return await message.answer(t("staff_invite_" + e.code, lang))
        await message.answer(t("staff_joined", lang, shop=esc(shop.name)))
        owner = await session.get(User, shop.owner_id)
        try:
            await message.bot.send_message(
                owner.telegram_id, t("staff_joined_owner", owner.language or "en", name=esc(user.name), shop=esc(shop.name))
            )
        except Exception:
            pass
    elif payload and payload.startswith("courier_"):
        try:
            shop = await members.accept_invite(session, payload[8:], user, "courier")
        except members.InviteError as e:
            key = f"courier_invite_{e.code}" if e.code in ("already", "full") else f"staff_invite_{e.code}"
            return await message.answer(t(key, lang))
        await message.answer(t("courier_joined", lang, shop=esc(shop.name)))
        owner = await session.get(User, shop.owner_id)
        try:
            await message.bot.send_message(
                owner.telegram_id, t("courier_joined_owner", owner.language or "en", name=esc(user.name), shop=esc(shop.name))
            )
        except Exception:
            pass


@router.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, state: FSMContext,
                    session: AsyncSession, user: User, lang: str):
    await state.clear()
    if user.language is None:
        await state.update_data(payload=command.args)
        return await message.answer(t("choose_lang"), reply_markup=lang_kb())
    await message.answer(t("welcome", lang), reply_markup=main_menu(lang))
    await apply_payload(message, session, user, lang, command.args)


@router.callback_query(F.data.startswith("lang:"))
async def set_lang(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User):
    user.language = cb.data.split(":")[1]
    payload = (await state.get_data()).get("payload")
    await state.clear()
    await cb.message.answer(t("welcome", user.language), reply_markup=main_menu(user.language))
    await apply_payload(cb.message, session, user, user.language, payload)
    await cb.answer(t("lang_set", user.language))


@router.message(Command("cancel"))
@router.message(F.text.in_(all_t("cancel")))  # the "❌ Cancel" reply-keyboard button, in any step
async def cancel(message: Message, state: FSMContext, lang: str):
    await state.clear()
    await message.answer(t("cancelled", lang), reply_markup=main_menu(lang))


# ---- main menu buttons (registered first so they work even mid-FSM) ----
@router.message(F.text.in_(all_t("menu_browse")))
async def m_browse(message: Message, state: FSMContext, session: AsyncSession, user: User, lang: str):
    await state.clear()
    await buyer.show_shops(message, session, lang)


@router.message(F.text.in_(all_t("menu_cart")))
async def m_cart(message: Message, state: FSMContext, session: AsyncSession, user: User, lang: str):
    await state.clear()
    await buyer.show_cart(message, session, user, lang)


@router.message(F.text.in_(all_t("menu_orders")))
async def m_orders(message: Message, state: FSMContext, session: AsyncSession, user: User, lang: str):
    await state.clear()
    await buyer.show_orders(message, session, user, lang)


@router.message(F.text.in_(all_t("menu_sell")))
async def m_sell(message: Message, state: FSMContext, session: AsyncSession, user: User, lang: str, bot: Bot):
    await state.clear()
    await seller.sell_entry(message, state, session, user, lang)


@router.message(F.text.in_(all_t("menu_lang")))
async def m_lang(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(t("choose_lang"), reply_markup=lang_kb())
