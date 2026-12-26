"""Search by typing: plain text in a private chat, sent when no step is waiting for an answer, searches products.

Inside a shop (User.current_shop_id) the search covers that shop and offers "Search all shops"; otherwise it covers
every active shop. Results are one message with a button per product (opening the full product card) and "More".
"More like this in other shops" under a product card (recommend.similar_elsewhere) answers the same way.
The query is kept in the conversation data because Telegram limits button data to 64 bytes.
This router is registered last, so commands, menu buttons and every other handler come first."""

from aiogram import F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers.buyer import price_label, send_product_card
from app.core.utils import esc
from app.i18n import t
from app.models import Shop, User
from app.services import catalog, recommend, search

router = Router()
PAGE = 8
TITLE_MAX = 40  # characters of a product title on its button


def _button_text(p, shop: Shop, everywhere: bool, lang: str) -> str:
    title = p.title if len(p.title) <= TITLE_MAX else p.title[: TITLE_MAX - 1] + "…"
    price = price_label(p, lang).replace("<s>", "").replace("</s>", "")  # buttons show no formatting
    return f"{title} · {price}" + (f" · {shop.name}" if everywhere else "")


async def _answer(target: Message, session: AsyncSession, lang: str, query: str, shop: Shop | None, page: int,
                  edit: bool) -> None:
    found = await search.find(session, query, shop_id=shop.id if shop else None, page=page, size=PAGE,
                              record_miss=True)
    q = esc(query)
    if found.items:
        text = (t("search_head_shop", lang, q=q, shop=esc(shop.name)) if shop
                else t("search_head_all", lang, q=q))
    else:
        text = (t("search_none_shop", lang, q=q, shop=esc(shop.name)) if shop
                else t("search_none_all", lang, q=q))
    b = InlineKeyboardBuilder()
    for p, s in found.items:
        b.button(text=_button_text(p, s, shop is None, lang), callback_data=f"sv:{p.id}")
    scope = shop.id if shop else 0
    if found.more:
        b.button(text=t("btn_search_more", lang), callback_data=f"sq:{scope}:{page + 1}")
    if shop:
        b.button(text=t("btn_search_all", lang), callback_data="sq:0:0")
    b.adjust(1)
    if edit:
        await target.edit_text(text, reply_markup=b.as_markup())
    else:
        await target.answer(text, reply_markup=b.as_markup())


async def _shop(session: AsyncSession, shop_id: int | None) -> Shop | None:
    shop = await catalog.get_shop(session, shop_id) if shop_id else None
    return shop if shop and shop.status == "active" else None


@router.message(F.chat.type == "private", F.text, ~F.text.startswith("/"), StateFilter(None))
async def on_text(message: Message, session: AsyncSession, user: User, lang: str, state: FSMContext):
    query = message.text.strip()[:100]
    await state.update_data(search=query)
    await _answer(message, session, lang, query, await _shop(session, user.current_shop_id), 0, edit=False)


@router.callback_query(F.data.regexp(r"^sq:\d+:\d+$"))
async def cb_page(cb: CallbackQuery, session: AsyncSession, lang: str, state: FSMContext):
    """sq:<shop id, 0 = every shop>:<page>"""
    query = (await state.get_data()).get("search")
    if not query:
        return await cb.answer(t("search_expired", lang), show_alert=True)
    _, scope, page = cb.data.split(":")
    await cb.answer()
    shop = await _shop(session, int(scope)) if int(scope) else None
    if int(page) == 0:  # "Search all shops": a new message, so the shop's results stay readable
        return await _answer(cb.message, session, lang, query, shop, 0, edit=False)
    await _answer(cb.message, session, lang, query, shop, int(page), edit=True)


@router.callback_query(F.data.regexp(r"^sv:\d+$"))
async def cb_view(cb: CallbackQuery, session: AsyncSession, user: User, lang: str):
    p = await catalog.get_product(session, int(cb.data.split(":")[1]))
    shop = await _shop(session, p.shop_id) if p else None
    if not p or p.status != "active" or not shop:
        return await cb.answer(t("no_products", lang), show_alert=True)
    await cb.answer()
    await send_product_card(cb.message, p, lang, session, user)


@router.callback_query(F.data.regexp(r"^sm:\d+$"))
async def cb_similar_elsewhere(cb: CallbackQuery, session: AsyncSession, lang: str):
    """"More like this in other shops" under a product card: sm:<product id>"""
    p = await catalog.get_product(session, int(cb.data.split(":")[1]))
    found = await recommend.similar_elsewhere(session, p) if p else []
    if not found:
        return await cb.answer(t("similar_none", lang), show_alert=True)
    await cb.answer()
    b = InlineKeyboardBuilder()
    for other, shop in found:
        b.button(text=_button_text(other, shop, True, lang), callback_data=f"sv:{other.id}")
    b.adjust(1)
    await cb.message.answer(t("similar_head", lang, title=esc(p.title)), reply_markup=b.as_markup())
