from decimal import Decimal

from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InputMediaPhoto,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
    WebAppInfo,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import delivery as delivery_tg
from app.bot.handlers import payments as pay_h
from app.bot.keyboards import main_menu
from app.bot.notify import notify_new_order
from app.bot.views import buyer_order_kb, item_name, order_text
from app.core.config import settings
from app.core.utils import esc, etb, norm_phone
from app.i18n import all_t, t
from app.models import DeliveryZone, ProductVariant, ShopPaymentAccount, User
from app.services import (
    addresses,
    alerts,
    insights,
    cart,
    catalog,
    delivery,
    discounts,
    deals,
    distance,
    flash_sales,
    friends,
    orders,
    plans,
    recommend,
    reviews,
    shop_profile,
    social_proof,
    variants,
)

router = Router()


class Checkout(StatesGroup):
    phone = State()
    location = State()
    pick = State()  # choosing one of the saved addresses
    landmark = State()
    zone = State()
    confirm = State()
    code = State()  # typing a discount code from the confirmation screen


# ---------------- browsing ----------------
async def show_shops(message: Message, session: AsyncSession, lang: str):
    featured = await plans.featured_ids(session)
    shops = await catalog.list_active_shops(session, featured)
    if not shops:
        return await message.answer(t("no_shops", lang))
    b = InlineKeyboardBuilder()
    for s in shops:
        rating = f" · {reviews.rating_label(s)}" if s.rating_count else ""
        b.button(
            text=f"{'🌟 ' if s.id in featured else ''}{'✔️ ' if s.verified else ''}{s.name} · {s.city}{rating}",
            callback_data=f"shop:{s.id}",
        )
    b.adjust(1)
    await message.answer(t("shops_title", lang), reply_markup=b.as_markup())


async def open_shop(
    message: Message, session: AsyncSession, user: User, lang: str, shop
):
    user.current_shop_id = shop.id
    b = InlineKeyboardBuilder()
    if settings.webapp_url:  # the visual storefront, opened straight on this shop
        b.button(
            text=t("btn_open_app", lang),
            web_app=WebAppInfo(url=f"{settings.webapp_url}?shop={shop.id}"),
        )
    b.button(text=t("all_items", lang), callback_data=f"cat:{shop.id}:0")
    for c in await catalog.list_categories(session):
        b.button(text=catalog.cat_name(c, lang), callback_data=f"cat:{shop.id}:{c.id}")
    b.button(text=t("btn_shop_reviews", lang), callback_data=f"shoprev:{shop.id}")
    b.button(text=t("btn_report", lang), callback_data=f"rpt:{shop.id}")
    for kind, url in shop_profile.link_urls(shop):  # the seller's channel and other pages, from their usernames
        b.button(text=t("link_" + kind, lang), url=url)
    b.adjust(*((1, 1, 2) if settings.webapp_url else (1, 2)))  # the last size repeats: everything after in pairs
    # short enough for a photo caption (1024 characters): the full texts are on the profile in the app
    info = [
        line
        for line in (
            f"🏠 {esc(shop.address)}" if shop.address else "",
            f"🕒 {esc(shop.hours)}" if shop.hours else "",
            f"🚚 {esc(shop.policy[:200])}{'…' if len(shop.policy) > 200 else ''}" if shop.policy else "",
            t("shop_since", lang, date=shop.created_at.strftime("%b %Y"),
              n=await shop_profile.delivered_count(session, shop.id)) if shop.created_at else "",
        )
        if line
    ]
    head = t(
        "shop_header",
        lang,
        name=esc(shop.name),
        desc=esc(shop.description[:300]),
        city=esc(shop.city),
        badge=t("verified_line", lang) if shop.verified else "",
        rating=reviews.rating_label(shop) or t("no_reviews_yet", lang),
    )
    text = "\n".join([head, *info]) + f"\n\n{t('pick_category', lang)}"
    picture = shop.cover_file_id or shop.logo_file_id
    if picture:
        await message.answer_photo(picture, caption=text, reply_markup=b.as_markup())
    else:
        await message.answer(text, reply_markup=b.as_markup())


@router.callback_query(F.data.startswith("shop:"))
async def cb_shop(cb: CallbackQuery, session: AsyncSession, user: User, lang: str):
    shop = await catalog.get_shop(session, int(cb.data.split(":")[1]))
    if shop and shop.status == "active":
        await open_shop(cb.message, session, user, lang, shop)
    await cb.answer()


CARDS_PER_PAGE = 5  # one message per product; more at once runs into Telegram's per-chat sending limit


@router.callback_query(F.data.startswith("cat:"))
async def cb_category(cb: CallbackQuery, session: AsyncSession, user: User, lang: str):
    """Every product as a full card (photo, details, description, buttons), CARDS_PER_PAGE at a time.
    callback data: cat:<shop>:<category, 0 = all>[:<offset>]"""
    _, shop_id, cat_id, *rest = cb.data.split(":")
    offset = int(rest[0]) if rest else 0
    products = await catalog.list_products(
        session, int(shop_id), int(cat_id) or None, limit=CARDS_PER_PAGE + 1, offset=offset
    )
    if not products:
        return await cb.answer(t("no_products", lang), show_alert=True)
    await cb.answer()
    for p in products[:CARDS_PER_PAGE]:
        await send_product_card(cb.message, p, lang, session, user)
    if len(products) > CARDS_PER_PAGE:
        b = InlineKeyboardBuilder()
        b.button(
            text=t("btn_more_products", lang),
            callback_data=f"cat:{shop_id}:{cat_id}:{offset + CARDS_PER_PAGE}",
        )
        await cb.message.answer(t("more_products_hint", lang), reply_markup=b.as_markup())


CAPTION_MAX = 1024  # Telegram's limit for a photo caption


def price_label(p, lang: str) -> str:
    """"1,500 ETB", or "from 1,200 ETB" when the variants cost different amounts; a sale shows the old price
    crossed out first."""
    price = (f"<s>{etb(p.compare_from)}</s> " if p.compare_from else "") + etb(p.price_from)
    return t("price_from", lang, price=price) if p.price_varies else price


def _details(p, lang: str) -> str:
    """Brand and condition, the options a buyer can choose between, then the descriptive details."""
    head = [t("brand_line", lang, brand=esc(p.brand))] if p.brand else []
    head.append(t("cond_" + p.condition, lang))
    lines = [" · ".join(head)]
    for o in p.options:  # only the values some switched-on variant has
        offered = [x for x in o["values"] if any(v.option_values.get(o["name"]) == x for v in p.active_variants)]
        lines.append(f"{esc(o['name'])}: {esc(', '.join(offered))}")
    lines += [f"• {esc(k)}: {esc(v)}" for k, v in p.attributes.items()]
    return "\n".join(lines)


def _product_text(p, lang: str, proof: str = "", limit: int | None = None) -> str:
    """The product card, with the "sold" and stars line (social_proof.line) under it. With `limit` the description
    is shortened so the whole card fits in that many characters (the markup is counted too, which errs on the safe
    side)."""
    fields = dict(
        title=esc(p.title),
        details=_details(p, lang),
        price=price_label(p, lang),
        stock=p.total_stock,
    )
    tail = "\n" + proof if proof else ""
    gap = "\n\n"  # the description is its own paragraph; without one no empty lines are left behind
    text = t("product_card", lang, desc=gap + esc(p.description) if p.description else "", **fields) + tail
    if limit is None or len(text) <= limit:
        return text
    room = limit - len(t("product_card", lang, desc=gap, **fields) + tail) - 1
    desc = p.description[: max(0, room)]
    while desc and len(esc(desc)) > room:  # escaping makes "<", ">", "&" longer, so shorten until it fits
        desc = desc[:-1]
    return t("product_card", lang, desc=gap + esc(desc.rstrip()) + "…", **fields) + tail


async def _proof(session: AsyncSession, p, lang: str) -> str:
    """The lines under the card: a flash sale's end time, then social_proof's lines."""
    facts = await social_proof.load(session, [p])
    lines = [flash_sales.label(p, lang), *social_proof.lines(facts, p, await catalog.get_shop(session, p.shop_id), lang)]
    return "\n".join(x for x in lines if x)


def _product_kb(p, idx: int, lang: str, related: recommend.Related):
    b = InlineKeyboardBuilder()
    n = len(p.photos)
    if n > 1:  # flip through the photos in place: the same message gets the next picture
        b.row(
            InlineKeyboardButton(text="◀", callback_data=f"pph:{p.id}:{(idx - 1) % n}"),
            InlineKeyboardButton(text=f"{idx + 1}/{n}", callback_data="noop"),
            InlineKeyboardButton(text="▶", callback_data=f"pph:{p.id}:{(idx + 1) % n}"),
        )
    ready = variants.buyable(p)
    if p.options and p.active_variants:  # the buyer picks a variant first (sold-out ones offer an alert)
        b.row(InlineKeyboardButton(text=t("btn_choose_options", lang), callback_data=f"opts:{p.id}"))
    elif ready:  # no options: the product's only variant
        b.row(InlineKeyboardButton(text=t("add_to_cart", lang), callback_data=f"addv:{ready[0].id}"))
    elif p.active_variants:  # sold out
        b.row(InlineKeyboardButton(text=t("btn_notify_back", lang), callback_data=f"notify:{p.active_variants[0].id}"))
    b.row(InlineKeyboardButton(text=t("q_btn_ask", lang), callback_data=f"ask:{p.id}"))
    # recommend.related: each button opens that product's card
    for key, others in (("btn_bought_together", related.together), ("btn_similar", related.similar)):
        for other in others:
            title = other.title if len(other.title) <= 30 else other.title[:29] + "…"
            b.row(InlineKeyboardButton(text=t(key, lang, title=title), callback_data=f"sv:{other.id}"))
    if related.elsewhere:
        b.row(InlineKeyboardButton(text=t("btn_similar_elsewhere", lang), callback_data=f"sm:{p.id}"))
    return b.as_markup()


async def send_product_card(message: Message, p, lang: str, session: AsyncSession, user: User):
    proof = await _proof(session, p, lang)
    kb = _product_kb(p, 0, lang, await recommend.related(session, p))
    if p.photos:
        await message.answer_photo(p.photos[0].file_id, caption=_product_text(p, lang, proof, CAPTION_MAX),
                                   reply_markup=kb)
    else:
        await message.answer(_product_text(p, lang, proof), reply_markup=kb)
    await insights.count_view(session, p.id, user.id)


@router.callback_query(F.data.startswith("pph:"))
async def cb_product_photo(cb: CallbackQuery, session: AsyncSession, lang: str):
    _, pid, idx = cb.data.split(":")
    p = await catalog.get_product(session, int(pid))
    if not p or p.status != "active" or not p.photos:
        return await cb.answer(t("no_products", lang), show_alert=True)
    i = int(idx) % len(p.photos)  # the photo list may have changed since the buttons were made
    await cb.message.edit_media(
        InputMediaPhoto(media=p.photos[i].file_id, caption=_product_text(p, lang, await _proof(session, p, lang), CAPTION_MAX)),
        reply_markup=_product_kb(p, i, lang, await recommend.related(session, p)),
    )
    await cb.answer()


@router.callback_query(F.data == "noop")
async def cb_noop(cb: CallbackQuery):
    await cb.answer()


@router.callback_query(F.data.startswith("opts:"))
async def cb_options(cb: CallbackQuery, session: AsyncSession, lang: str):
    """One button per variant: in-stock ones add to the cart, sold-out ones are shown but do nothing."""
    p = await catalog.get_product(session, int(cb.data.split(":")[1]))
    if not p or p.status != "active":
        return await cb.answer(t("no_products", lang), show_alert=True)
    b = InlineKeyboardBuilder()
    for v in p.active_variants:
        if v.stock > 0:
            b.button(text=f"{v.label} — {etb(v.price)}", callback_data=f"addv:{v.id}")
        else:  # sold out: ask to be told when it's back
            b.button(text=f"{v.label} — {t('variant_sold_out', lang)} 🔔", callback_data=f"notify:{v.id}")
    b.adjust(1)
    await cb.message.answer(
        t("choose_variant", lang, title=esc(p.title)), reply_markup=b.as_markup()
    )
    await cb.answer()


@router.callback_query(F.data.regexp(r"^notify:\d+$"))
async def cb_notify(cb: CallbackQuery, session: AsyncSession, user: User, lang: str):
    v = await session.get(ProductVariant, int(cb.data.split(":")[1]))
    if not v or not v.active:
        return await cb.answer()
    if not await alerts.request_alert(session, user, v):
        return await cb.answer(t("notify_in_stock", lang), show_alert=True)
    await cb.answer(t("notify_set", lang), show_alert=True)


@router.callback_query(F.data == "showcart")
async def cb_show_cart(cb: CallbackQuery, session: AsyncSession, user: User, lang: str):
    await show_cart(cb.message, session, user, lang)
    await cb.answer()


@router.callback_query(F.data == "remoff")
async def cb_reminders_off(cb: CallbackQuery, user: User, lang: str):
    user.reminders_off = True
    await cb.message.edit_reply_markup(reply_markup=None)
    await cb.answer(t("reminders_stopped", lang), show_alert=True)


# ---------------- cart ----------------
@router.callback_query(F.data.startswith("addv:"))
async def cb_add(cb: CallbackQuery, session: AsyncSession, user: User, lang: str):
    v = await session.get(ProductVariant, int(cb.data.split(":")[1]))
    if not v:
        return await cb.answer()
    ok, reset = await cart.add(session, user.id, v)
    if not ok:
        return await cb.answer(t("out_of_stock", lang), show_alert=True)
    await cb.answer(
        t("switched_shop", lang) if reset else t("added", lang), show_alert=reset
    )


async def show_cart(message: Message, session: AsyncSession, user: User, lang: str):
    rows = await cart.get_items(session, user.id)
    if not rows:
        return await message.answer(t("cart_empty", lang))
    total = sum(v.price * c.qty for c, v, _p in rows)
    lines = "\n".join(
        f"• {esc(item_name(p.title, v.label))} × {c.qty} — {etb(v.price * c.qty)}"
        for c, v, p in rows
    )
    b = InlineKeyboardBuilder()
    b.button(text=t("checkout", lang), callback_data="checkout")
    b.button(text=t("clear_cart", lang), callback_data="cart_clear")
    await message.answer(
        f"{t('cart_title', lang)}\n{lines}\n\n💰 <b>{etb(total)}</b>",
        reply_markup=b.as_markup(),
    )


@router.callback_query(F.data == "cart_clear")
async def cb_clear(cb: CallbackQuery, session: AsyncSession, user: User, lang: str):
    await cart.clear(session, user.id)
    await cb.message.edit_text(t("cart_cleared", lang))
    await cb.answer()


# ---------------- checkout (cash on delivery) ----------------
def _phone_kb(lang: str):
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t("share_phone", lang), request_contact=True)],
            [KeyboardButton(text=t("cancel", lang))],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )


async def _ask_location(message: Message, lang: str):
    """Location is optional: the buyer can share a pin, skip it and type the address, or cancel the checkout."""
    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t("share_location", lang), request_location=True)],
            [KeyboardButton(text=t("skip_location", lang))],
            [KeyboardButton(text=t("cancel", lang))],
        ],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
    await message.answer(t("ask_location", lang), reply_markup=kb)


async def _address_book_kb(session: AsyncSession, user: User, lang: str):
    b = InlineKeyboardBuilder()
    for a in (await addresses.list_addresses(session, user.id))[:3]:
        b.row(
            InlineKeyboardButton(
                text=f"{'📍 ' if a.lat is not None else ''}{a.address[:42]}",
                callback_data=f"addr:{a.id}",
            ),
            InlineKeyboardButton(text="🗑", callback_data=f"addrdel:{a.id}"),
        )
    b.row(InlineKeyboardButton(text=t("addr_new", lang), callback_data="addr:new"))
    b.row(InlineKeyboardButton(text=t("cancel", lang), callback_data="cancel_checkout"))
    return b.as_markup()


async def _start_address(
    message: Message, state: FSMContext, session: AsyncSession, user: User, lang: str
):
    """Offer the buyer's saved addresses first; with none saved go straight to the (optional) location step."""
    if await addresses.list_addresses(session, user.id):
        await state.set_state(Checkout.pick)
        return await message.answer(
            t("addr_pick_title", lang),
            reply_markup=await _address_book_kb(session, user, lang),
        )
    await state.update_data(lat=None, lng=None)
    await state.set_state(Checkout.location)
    await _ask_location(message, lang)


@router.callback_query(F.data == "checkout")
async def cb_checkout(
    cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, lang: str
):
    if not await cart.get_items(session, user.id):
        return await cb.answer(t("cart_empty", lang), show_alert=True)
    await cb.answer()
    if user.phone:
        await _start_address(cb.message, state, session, user, lang)
    else:
        await state.set_state(Checkout.phone)
        await cb.message.answer(
            t("ask_phone", lang), reply_markup=_phone_kb(lang)
        )


@router.message(Checkout.phone)
async def got_phone(
    message: Message, state: FSMContext, session: AsyncSession, user: User, lang: str
):
    phone = norm_phone(
        message.contact.phone_number if message.contact else (message.text or "")
    )
    if not phone:
        return await message.answer(t("bad_phone", lang))
    user.phone = phone
    await _start_address(message, state, session, user, lang)


@router.callback_query(Checkout.pick, F.data == "addr:new")
async def cb_addr_new(cb: CallbackQuery, state: FSMContext, lang: str):
    await cb.answer()
    await state.update_data(lat=None, lng=None)
    await state.set_state(Checkout.location)
    await _ask_location(cb.message, lang)


@router.callback_query(Checkout.pick, F.data.regexp(r"^addr:\d+$"))
async def cb_addr_use(
    cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, lang: str
):
    a = await addresses.get_address(session, user, int(cb.data.split(":")[1]))
    if not a:
        return await cb.answer()
    await cb.answer()
    await state.update_data(lat=a.lat, lng=a.lng)
    await _after_address(cb.message, state, session, user, lang, a.address)


@router.callback_query(Checkout.pick, F.data.regexp(r"^addrdel:\d+$"))
async def cb_addr_delete(
    cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, lang: str
):
    removed = await addresses.delete_address(session, user, int(cb.data.split(":")[1]))
    await cb.answer(t("addr_removed", lang) if removed else "")
    if await addresses.list_addresses(session, user.id):
        await cb.message.edit_reply_markup(
            reply_markup=await _address_book_kb(session, user, lang)
        )
    else:
        await cb.message.edit_text(t("addr_none_left", lang))
        await state.update_data(lat=None, lng=None)
        await state.set_state(Checkout.location)
        await _ask_location(cb.message, lang)


async def _ask_landmark(message: Message, state: FSMContext, lang: str, ack: str):
    """`ack` is sent with ReplyKeyboardRemove so the "Share location" keyboard disappears. A message carries only
    one keyboard, so the question follows separately with inline Change location / Cancel buttons."""
    await state.set_state(Checkout.landmark)
    await message.answer(ack, reply_markup=ReplyKeyboardRemove())
    pinned = (await state.get_data()).get("lat") is not None
    b = InlineKeyboardBuilder()
    b.button(text=t("btn_change_location", lang), callback_data="loc_back")
    b.button(text=t("cancel", lang), callback_data="cancel_checkout")
    await message.answer(
        t("ask_landmark" if pinned else "ask_address_only", lang),
        reply_markup=b.as_markup(),
    )


@router.message(Checkout.location, F.text.in_(all_t("skip_location")))
async def loc_skip(message: Message, state: FSMContext, lang: str):
    await state.update_data(lat=None, lng=None)
    await _ask_landmark(message, state, lang, t("loc_skipped", lang))


@router.message(Checkout.location, F.location)
async def got_pin(message: Message, state: FSMContext, lang: str):
    await state.update_data(
        lat=message.location.latitude, lng=message.location.longitude
    )
    await _ask_landmark(message, state, lang, t("loc_received", lang))


@router.message(Checkout.landmark, F.location)
async def got_pin_again(message: Message, state: FSMContext, lang: str):
    """A second pin while the landmark is being asked replaces the first one."""
    await state.update_data(
        lat=message.location.latitude, lng=message.location.longitude
    )
    await _ask_landmark(message, state, lang, t("loc_updated", lang))


@router.callback_query(Checkout.landmark, F.data == "loc_back")
async def cb_loc_back(cb: CallbackQuery, state: FSMContext, lang: str):
    await cb.answer()
    await state.update_data(lat=None, lng=None)
    await state.set_state(Checkout.location)
    await _ask_location(cb.message, lang)


async def _after_address(
    message: Message,
    state: FSMContext,
    session: AsyncSession,
    user: User,
    lang: str,
    address: str,
):
    """Address captured -> the fee by distance (buyer pin + shop with distance pricing), else a delivery zone if the
    shop defined any, otherwise straight to confirmation."""
    await state.update_data(address=address[:300], zone_id=None)
    rows = await cart.get_items(session, user.id)
    shop = await catalog.get_shop(session, rows[0][2].shop_id)
    data = await state.get_data()
    try:
        if distance.quote(shop, data.get("lat"), data.get("lng")) is not None:
            return await _confirm(message, state, session, user, lang)
    except distance.TooFar as e:
        b = InlineKeyboardBuilder()
        b.button(text=t("btn_change_address", lang), callback_data="chg_addr")
        b.button(text=t("cancel", lang), callback_data="cancel_checkout")
        b.adjust(1)
        await state.set_state(Checkout.zone)  # where Change address / Cancel are handled
        return await message.answer(t("too_far", lang, km=e.km, max=e.max_km), reply_markup=b.as_markup())
    zones = await delivery.list_zones(session, shop.id)
    if not zones:
        return await _confirm(message, state, session, user, lang)
    b = InlineKeyboardBuilder()
    for z in zones:
        b.button(
            text=f"{z.name} — {etb(z.fee) if z.fee else t('free', lang)}",
            callback_data=f"zone:{z.id}",
        )
    b.adjust(2)
    b.row(
        InlineKeyboardButton(
            text=t("btn_change_address", lang), callback_data="chg_addr"
        )
    )
    b.row(InlineKeyboardButton(text=t("cancel", lang), callback_data="cancel_checkout"))
    await state.set_state(Checkout.zone)
    await message.answer(t("choose_zone", lang), reply_markup=b.as_markup())


@router.callback_query(Checkout.zone, F.data.startswith("zone:"))
async def cb_zone(
    cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, lang: str
):
    z = await session.get(DeliveryZone, int(cb.data.split(":")[1]))
    rows = await cart.get_items(session, user.id)
    if not (z and z.active and rows and z.shop_id == rows[0][2].shop_id):
        return await cb.answer()
    await state.update_data(zone_id=z.id)
    await cb.answer()
    await _confirm(cb.message, state, session, user, lang)


async def _confirm(
    message: Message, state: FSMContext, session: AsyncSession, user: User, lang: str
):
    data = await state.get_data()
    rows = await cart.get_items(session, user.id)
    subtotal = sum(v.price * c.qty for c, v, _p in rows)
    count = sum(c.qty for c, _v, _p in rows)
    items = "\n".join(f"• {esc(item_name(p.title, v.label))} × {c.qty}" for c, v, p in rows)
    shop = await catalog.get_shop(session, rows[0][2].shop_id)
    zone = (
        await session.get(DeliveryZone, data["zone_id"])
        if data.get("zone_id")
        else None
    )
    if not data.get("discount_code") and not data.get("own_code_offered"):
        mine = await friends.my_code(session, shop.id, user.id)  # e.g. from a friend's invite: fill it in once
        if mine:
            data["discount_code"] = mine.code
            await state.update_data(discount_code=mine.code, own_code_offered=True)
    try:
        price = await deals.items_price(session, shop, subtotal, count, data.get("discount_code"), user.id)
    except discounts.BadCode:  # e.g. used up meanwhile: drop it, the buyer can enter another
        await state.update_data(discount_code=None)
        price = await deals.items_price(session, shop, subtotal, count, None, user.id)
    by_distance = distance.quote(shop, data.get("lat"), data.get("lng"))  # too far was handled before
    base_fee = by_distance[1] if by_distance else (zone.fee if zone else Decimal(0))
    fee = discounts.delivery_fee(shop, base_fee, price.after)
    label = t("km_label", lang, km=by_distance[0]) if by_distance else (zone.name if zone else None)
    delivery_line = f"🚚 {esc(label)} — {etb(fee) if fee else t('free', lang)}\n" if label else ""
    if price.code_off:
        delivery_line = t("discount_line", lang, code=esc(price.code.code), amount=etb(price.code_off)) + "\n" + delivery_line
    if price.deal_off:
        delivery_line = t("deal_line", lang, percent=price.deal.percent, amount=etb(price.deal_off)) + "\n" + delivery_line
    if shop.free_delivery_over is not None and fee:
        delivery_line += t("free_delivery_from", lang, amount=etb(shop.free_delivery_over)) + "\n"
    await state.set_state(Checkout.confirm)
    kb = await pay_h.methods_kb(session, shop, user.id, lang)
    if shop.accept_cod and await orders.cod_blocked(session, shop.id, user.id):
        delivery_line += t("cod_blocked", lang) + "\n"
    kb.inline_keyboard.insert(
        len(kb.inline_keyboard) - 1,
        [
            InlineKeyboardButton(
                text=t("btn_change_address", lang), callback_data="chg_addr"
            )
        ],
    )
    kb.inline_keyboard.insert(
        len(kb.inline_keyboard) - 1,
        [InlineKeyboardButton(text=t("btn_discount_code", lang), callback_data="dcode")],
    )
    await message.answer(
        t(
            "confirm_order",
            lang,
            items=items,
            delivery=delivery_line,
            total=etb(price.after + fee),
            address=esc(data.get("address", "")),
            phone=user.phone,
        )
        + "\n\n"
        + t("pay_choose", lang),
        reply_markup=kb,
    )


def _bad_code_text(reason: str, minimum, lang: str) -> str:
    return t("code_" + reason, lang, amount=etb(minimum) if minimum is not None else "")


@router.callback_query(Checkout.confirm, F.data == "dcode")
async def cb_discount_code(cb: CallbackQuery, state: FSMContext, lang: str):
    await state.set_state(Checkout.code)
    await cb.message.answer(t("ask_discount_code", lang))
    await cb.answer()


@router.message(Checkout.code, F.text)
async def got_discount_code(message: Message, state: FSMContext, session: AsyncSession, user: User, lang: str):
    rows = await cart.get_items(session, user.id)
    if not rows:
        await state.clear()
        return await message.answer(t("cart_empty", lang))
    subtotal = sum(v.price * c.qty for c, v, _p in rows)
    try:
        _dc, off = await discounts.quote(session, rows[0][2].shop_id, message.text, subtotal, user.id)
    except discounts.BadCode as e:
        await message.answer(_bad_code_text(e.reason, e.minimum, lang))
    else:
        await state.update_data(discount_code=discounts.normalize(message.text))
        await message.answer(t("code_applied", lang, amount=etb(off)))
    await _confirm(message, state, session, user, lang)


@router.message(Checkout.location, F.text)
async def got_address_text(
    message: Message, state: FSMContext, session: AsyncSession, user: User, lang: str
):
    await message.answer(
        t("addr_noted", lang), reply_markup=ReplyKeyboardRemove()
    )  # also hides the "Share location" keyboard
    await _after_address(message, state, session, user, lang, message.text.strip())


@router.message(Checkout.landmark, F.text)
async def got_landmark(
    message: Message, state: FSMContext, session: AsyncSession, user: User, lang: str
):
    await _after_address(message, state, session, user, lang, message.text.strip())


@router.callback_query(
    StateFilter(Checkout.pick, Checkout.zone, Checkout.confirm), F.data == "chg_addr"
)
async def cb_change_address(
    cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, lang: str
):
    await cb.answer()
    await _start_address(cb.message, state, session, user, lang)


@router.callback_query(StateFilter(Checkout), F.data == "cancel_checkout")
async def cb_cancel_checkout(cb: CallbackQuery, state: FSMContext, lang: str):
    await state.clear()
    await cb.message.answer(t("cancelled", lang), reply_markup=main_menu(lang))
    await cb.answer()


@router.callback_query(Checkout.confirm, F.data.startswith("pay:"))
async def cb_pay(
    cb: CallbackQuery,
    state: FSMContext,
    session: AsyncSession,
    user: User,
    lang: str,
    bot: Bot,
):
    data = await state.get_data()
    choice = cb.data.split(":")[1]
    zone = (
        await session.get(DeliveryZone, data["zone_id"])
        if data.get("zone_id")
        else None
    )
    account = (
        None if choice == "cod" else await session.get(ShopPaymentAccount, int(choice))
    )
    if choice != "cod" and account is None:
        return await cb.answer()
    try:
        order = await orders.place_order(
            session,
            user,
            user.phone,
            data.get("address", ""),
            data.get("lat"),
            data.get("lng"),
            account,
            zone,
            data.get("discount_code"),
        )
    except orders.TooFar as e:
        await state.clear()
        return await cb.answer(t("too_far", lang, km=e.km, max=e.max_km), show_alert=True)
    except orders.BadDiscount as e:  # used up or expired since it was entered
        await state.update_data(discount_code=None)
        await cb.answer(_bad_code_text(e.reason, e.minimum, lang), show_alert=True)
        return await _confirm(cb.message, state, session, user, lang)
    except orders.OutOfStock as e:
        await state.clear()
        return await cb.answer(f"{e}: {t('out_of_stock', lang)}", show_alert=True)
    except orders.BadPaymentMethod:
        return await cb.answer(t("no_methods", lang), show_alert=True)
    except orders.CodNotAllowed:
        return await cb.answer(t("cod_blocked", lang), show_alert=True)
    except orders.ShopUnavailable:
        await state.clear()
        await cart.clear(session, user.id)
        return await cb.answer(t("shop_unavailable", lang), show_alert=True)
    except orders.BadDeliveryZone:
        await state.clear()
        return await cb.answer(t("choose_zone", lang), show_alert=True)
    if not order:
        await state.clear()
        return await cb.answer(t("cart_empty", lang), show_alert=True)
    await cb.answer()
    _saved, new_address = await addresses.save_address(
        session, user, data.get("address", ""), data.get("lat"), data.get("lng")
    )
    if account is None:  # cash on delivery: seller is notified right away
        await state.clear()
        await cb.message.answer(
            t("order_placed", lang, code=order.code), reply_markup=main_menu(lang)
        )
        await notify_new_order(bot, session, order)
    else:  # pay first, then send the reference; seller hears about it once payment is verified
        await pay_h.send_instructions(cb.message, state, order, account, lang)
    if new_address:
        await cb.message.answer(t("addr_saved_note", lang))


# ---------------- orders ----------------
async def show_orders(message: Message, session: AsyncSession, user: User, lang: str):
    rows = await orders.list_buyer_orders(session, user.id)
    if not rows:
        return await message.answer(t("no_orders", lang))
    for o in rows:
        await message.answer(
            order_text(o, await orders.get_items(session, o.id), lang),
            reply_markup=buyer_order_kb(o, lang),
        )


@router.callback_query(F.data.startswith("recv:"))
async def cb_received(
    cb: CallbackQuery, session: AsyncSession, user: User, lang: str, bot: Bot
):
    o = await orders.get_order(session, int(cb.data.split(":")[1]))
    if not o or o.buyer_id != user.id or o.status not in orders.CONFIRMABLE:
        return await cb.answer()
    await orders.confirm(session, o, "buyer")
    await session.commit()
    await cb.message.edit_text(t("received_thanks", lang))
    await cb.answer()
    await delivery_tg.after_confirmed(bot, session, o)


@router.callback_query(F.data.startswith("nrecv:"))
async def cb_not_received(cb: CallbackQuery, session: AsyncSession, user: User, lang: str, bot: Bot):
    """The buyer says a reported delivery did not arrive: the shop is told and must deliver or cancel."""
    o = await orders.get_order(session, int(cb.data.split(":")[1]))
    if not o or o.buyer_id != user.id or not await orders.report_problem(session, o):
        return await cb.answer()
    await session.commit()
    await cb.message.edit_text(t("problem_reported_buyer", lang, code=o.code), reply_markup=buyer_order_kb(o, lang))
    await cb.answer()
    await delivery_tg.after_problem(bot, session, o)
