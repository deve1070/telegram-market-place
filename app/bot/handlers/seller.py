import asyncio
import re
from collections import defaultdict
from decimal import Decimal, InvalidOperation

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import BufferedInputFile, CallbackQuery, Message, WebAppInfo
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.dispatch import after_status_change
from app.bot.notify import notify_buyer_status
from app.bot.views import order_text, seller_order_kb
from app.core.config import settings
from app.core.utils import SLUG_RE, esc, etb, norm_phone
from app.i18n import t
from app.models import Product, ProductPhoto, Shop, User
from app.bot.handlers.plans import plan_status_line
from app.services import entitlements
from app.services import (
    catalog,
    channels,
    courier,
    discounts,
    insights,
    members,
    orders,
    photos,
    plans,
    poster,
    variants,
    verification,
)

router = Router()


class RegShop(StatesGroup):
    name = State()
    slug = State()
    phone = State()
    city = State()


class AddProduct(StatesGroup):
    photo = State()
    title = State()
    price = State()
    stock = State()
    condition = State()
    brand = State()
    category = State()


def _num(text: str, integer=False):
    try:
        v = Decimal(text.replace(",", "").strip())
    except (InvalidOperation, AttributeError):
        return None
    if v <= 0 or (integer and v != v.to_integral_value()):
        return None
    return int(v) if integer else v.quantize(Decimal("0.01"))


# ---------------- entry ----------------
async def sell_entry(message: Message, state: FSMContext, session: AsyncSession, user: User, lang: str):
    m = await members.get_membership(session, user.id)
    if not m:
        await state.set_state(RegShop.name)
        return await message.answer(t("sell_intro", lang) + "\n(/cancel)")
    shop = m.shop
    if shop.status != "active":
        return await message.answer(t("shop_pending", lang))
    b = InlineKeyboardBuilder()
    if settings.webapp_url:  # the full dashboard inside Telegram
        b.button(text=t("btn_dashboard", lang), web_app=WebAppInfo(url=f"{settings.webapp_url}?view=seller"))
    b.button(text=t("add_product", lang), callback_data="s:add")
    b.button(text=t("my_products", lang), callback_data="s:prods")
    b.button(text=t("shop_orders", lang), callback_data="s:orders")
    b.button(text=t("btn_review", lang), callback_data="s:review")
    b.button(text=t("btn_post_channel", lang), callback_data="s:channel")
    b.button(text=t("btn_export", lang), callback_data="s:export")
    if m.is_owner:  # money, plan, staff and settings are the owner's
        b.button(text=t("btn_payments", lang), callback_data="s:pay")
        b.button(text=t("btn_zones", lang), callback_data="s:zones")
    b.button(text=t("btn_my_reviews", lang), callback_data="s:reviews")
    if m.is_owner:
        b.button(text=t("btn_plan", lang), callback_data="s:plan")
        b.button(text=t("btn_verify", lang), callback_data="s:verify")
        b.button(text=t("btn_staff", lang), callback_data="s:staff")
        b.button(text=t("btn_couriers", lang), callback_data="s:cour")
        b.button(text=t("btn_codes", lang), callback_data="s:codes")
        b.button(text=t("btn_bcast", lang), callback_data="s:bcast")
        b.button(text=t("btn_refer", lang), callback_data="s:refer")
    b.button(text=t("share_link", lang), callback_data="s:link")
    if not m.is_owner:
        b.button(text=t("btn_leave_shop", lang), callback_data="s:leave")
    b.adjust(*((1, 2) if settings.webapp_url else (2,)))
    if not m.is_owner:
        return await message.answer(t("staff_menu", lang, name=esc(shop.name)), reply_markup=b.as_markup())
    vstatus = await verification.status_for_shop(session, shop)
    vline = f"\n{t('verify_line_' + vstatus, lang)}" if vstatus != "none" else ""
    await message.answer(f"{t('seller_menu', lang, name=esc(shop.name))}\n{await plan_status_line(session, shop, lang)}{vline}",
                         reply_markup=b.as_markup())


# ---------------- shop registration ----------------
@router.message(RegShop.name, F.text)
async def reg_name(message: Message, state: FSMContext, lang: str, bot: Bot):
    await state.update_data(name=message.text.strip()[:100])
    await state.set_state(RegShop.slug)
    await message.answer(t("reg_slug", lang, bot=(await bot.me()).username))


@router.message(RegShop.slug, F.text)
async def reg_slug(message: Message, state: FSMContext, session: AsyncSession, lang: str):
    slug = message.text.strip().lower()
    if not SLUG_RE.match(slug):
        return await message.answer(t("slug_invalid", lang))
    if await catalog.get_shop_by_slug(session, slug):
        return await message.answer(t("slug_taken", lang))
    await state.update_data(slug=slug)
    await state.set_state(RegShop.phone)
    await message.answer(t("reg_phone", lang))


@router.message(RegShop.phone, F.text)
async def reg_phone(message: Message, state: FSMContext, lang: str):
    phone = norm_phone(message.text)
    if not phone:
        return await message.answer(t("bad_phone", lang))
    await state.update_data(phone=phone)
    await state.set_state(RegShop.city)
    await message.answer(t("reg_city", lang))


@router.message(RegShop.city, F.text)
async def reg_city(message: Message, state: FSMContext, session: AsyncSession, user: User, lang: str, bot: Bot):
    d = await state.get_data()
    await state.clear()
    shop = Shop(owner_id=user.id, slug=d["slug"], name=d["name"], phone=d["phone"], city=message.text.strip()[:60],
                referred_by_shop_id=user.referred_by_shop_id)  # set if they came through another seller's link
    session.add(shop)
    await session.flush()
    await message.answer(t("reg_done", lang))
    b = InlineKeyboardBuilder()
    b.button(text="✅ Approve", callback_data=f"shopok:{shop.id}")
    b.button(text="❌ Reject", callback_data=f"shopno:{shop.id}")
    text = (f"🆕 <b>Shop request</b>\n{esc(shop.name)} (@{esc(shop.slug)})\n📍 {esc(shop.city)} · 📞 {shop.phone}\n"
            f"Owner: {esc(user.name)} (id {user.telegram_id})")
    for admin_id in settings.admin_id_set:
        try:
            await bot.send_message(admin_id, text, reply_markup=b.as_markup())
        except Exception:
            pass


# ---------------- seller menu ----------------
async def _my_active_shop(session: AsyncSession, user: User):
    """The active shop the user works for, as owner or staff."""
    m = await members.active_membership(session, user.id)
    return m.shop if m else None


# ---------------- referrals (owner only) ----------------
@router.callback_query(F.data == "s:refer")
async def cb_refer(cb: CallbackQuery, session: AsyncSession, user: User, lang: str, bot: Bot):
    m = await members.active_membership(session, user.id, owner_only=True)
    if not m:
        return await cb.answer(t("owner_only", lang), show_alert=True)
    link = f"https://t.me/{(await bot.me()).username}?start=ref_{m.shop.slug}"
    await cb.message.answer(t("referral_info", lang, link=link, days=plans.REFERRAL_DAYS))
    await cb.answer()


# ---------------- courier link (owner and staff) ----------------
@router.callback_query(F.data.regexp(r"^cour:\d+$"))
async def cb_courier(cb: CallbackQuery, session: AsyncSession, user: User, lang: str):
    m = await members.active_membership(session, user.id)
    o = await orders.get_order(session, int(cb.data.split(":")[1]))
    if not (m and o and o.shop_id == m.shop.id and o.status in courier.OPEN_STATUSES and settings.public_url):
        return await cb.answer()
    token = courier.link_for(o)
    await cb.message.answer(t("courier_link", lang, code=o.code, url=f"{settings.public_url}/c/{token}",
                              days=courier.COURIER_VALID.days))
    await cb.answer()


# ---------------- order export (owner and staff) ----------------
@router.callback_query(F.data == "s:export")
async def cb_export(cb: CallbackQuery, session: AsyncSession, user: User, lang: str, bot: Bot):
    m = await members.active_membership(session, user.id)
    if not m:
        return await cb.answer(t("not_active", lang), show_alert=True)
    if not (await entitlements.effective_plan(session, m.shop)).insights:
        plan = await entitlements.effective_plan(session, m.shop)
        return await cb.answer(t("plan_feature", lang, plan=plan.name), show_alert=True)
    await cb.answer()
    await insights.send_export(bot, session, m.shop, user.telegram_id, lang)


# ---------------- discount codes (owner only) ----------------
class CodeForm(StatesGroup):
    text = State()


def _code_label(c, lang: str) -> str:
    off = f"{c.value:g}%" if c.kind == "percent" else etb(c.value)
    uses = f"{c.used}/{c.max_uses}" if c.max_uses else str(c.used)
    return f"{'✅' if c.active else '⏸'} {c.code} −{off} · {uses}" + (f" · 👤 {c.partner}" if c.partner else "")


async def _codes_view(session: AsyncSession, shop: Shop, lang: str):
    codes = await discounts.list_codes(session, shop.id)
    b = InlineKeyboardBuilder()
    for c in codes[:20]:
        b.button(text=_code_label(c, lang), callback_data=f"dctog:{c.id}")
    b.button(text=t("btn_code_new", lang), callback_data="dcnew")
    b.adjust(1)
    text = t("codes_title", lang) if codes else t("codes_none", lang)
    for c in codes[:20]:
        if c.partner:  # a creator's code: what they brought in and what the shop owes them
            st = await discounts.partner_stats(session, c)
            text += "\n" + t("code_partner_line", lang, name=esc(c.partner), code=c.code, orders=st.orders,
                              sales=etb(st.sales), owed=etb(st.owed))
    return text, b.as_markup()


@router.callback_query(F.data == "s:codes")
async def cb_codes(cb: CallbackQuery, session: AsyncSession, user: User, lang: str):
    m = await members.active_membership(session, user.id, owner_only=True)
    if not m:
        return await cb.answer(t("owner_only", lang), show_alert=True)
    text, kb = await _codes_view(session, m.shop, lang)
    await cb.message.answer(text, reply_markup=kb)
    await cb.answer()


@router.callback_query(F.data.regexp(r"^dctog:\d+$"))
async def cb_code_toggle(cb: CallbackQuery, session: AsyncSession, user: User, lang: str):
    from app.models import DiscountCode

    m = await members.active_membership(session, user.id, owner_only=True)
    c = await session.get(DiscountCode, int(cb.data.split(":")[1]))
    if not (m and c and c.shop_id == m.shop.id):
        return await cb.answer()
    c.active = not c.active
    text, kb = await _codes_view(session, m.shop, lang)
    await cb.message.edit_text(text, reply_markup=kb)
    await cb.answer(t("code_on" if c.active else "code_off", lang))


@router.callback_query(F.data == "dcnew")
async def cb_code_new(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, lang: str):
    if not await members.active_membership(session, user.id, owner_only=True):
        return await cb.answer()
    await state.set_state(CodeForm.text)
    await cb.message.answer(t("code_new_help", lang) + "\n(/cancel)")
    await cb.answer()


_CODE_INPUT = re.compile(r"^\s*([A-Za-z0-9_-]{3,20})\s+(\d+(?:[.,]\d+)?)\s*(%?)\s*$")


@router.message(CodeForm.text, F.text)
async def got_code(message: Message, state: FSMContext, session: AsyncSession, user: User, lang: str):
    """"EID10 10%" = 10 percent off; "WELCOME 100" = 100 ETB off. Limits are set in the dashboard."""
    m = await members.active_membership(session, user.id, owner_only=True)
    if not m:
        return await state.clear()
    found = _CODE_INPUT.match(message.text)
    if not found:
        return await message.answer(t("code_new_help", lang))
    code, value, pct = found.group(1), Decimal(found.group(2).replace(",", ".")), found.group(3)
    try:
        c = await discounts.create(session, m.shop, code, "percent" if pct else "fixed", value)
    except discounts.Invalid as e:
        return await message.answer(t("code_invalid_" + e.code, lang))
    except entitlements.NotInPlan as e:
        await state.clear()
        return await message.answer(t("plan_feature", lang, plan=e.plan.name))
    await state.clear()
    await message.answer(t("code_created", lang, code=c.code))
    text, kb = await _codes_view(session, m.shop, lang)
    await message.answer(text, reply_markup=kb)


# ---------------- staff (owner only) ----------------
async def _staff_view(session: AsyncSession, shop: Shop, lang: str):
    rows = await members.list_members(session, shop.id)
    b = InlineKeyboardBuilder()
    lines = []
    for u, role in rows:
        lines.append(f"{'👑' if role == 'owner' else '👤'} {esc(u.name or str(u.telegram_id))}")
        if role == "staff":
            b.button(text=f"❌ {u.name or u.telegram_id}"[:60], callback_data=f"strm:{u.id}")
    b.button(text=t("btn_invite_staff", lang), callback_data="stinv")
    b.adjust(1)
    return t("staff_title", lang, members="\n".join(lines)), b.as_markup()


@router.callback_query(F.data == "s:staff")
async def cb_staff(cb: CallbackQuery, session: AsyncSession, user: User, lang: str):
    m = await members.active_membership(session, user.id, owner_only=True)
    if not m:
        return await cb.answer(t("owner_only", lang), show_alert=True)
    text, kb = await _staff_view(session, m.shop, lang)
    await cb.message.answer(text, reply_markup=kb)
    await cb.answer()


@router.callback_query(F.data == "stinv")
async def cb_staff_invite(cb: CallbackQuery, session: AsyncSession, user: User, lang: str, bot: Bot):
    m = await members.active_membership(session, user.id, owner_only=True)
    if not m:
        return await cb.answer(t("owner_only", lang), show_alert=True)
    try:
        token = await members.create_invite(session, m.shop, "staff")
    except entitlements.NotInPlan as e:
        return await cb.answer(t("plan_staff_full", lang, plan=e.plan.name, n=e.limit), show_alert=True)
    link = f"https://t.me/{(await bot.me()).username}?start=staff_{token}"
    await cb.message.answer(t("staff_invite_link", lang, link=link, hours=int(members.INVITE_VALID.total_seconds() // 3600)))
    await cb.answer()


@router.callback_query(F.data.regexp(r"^strm:\d+$"))
async def cb_staff_remove(cb: CallbackQuery, session: AsyncSession, user: User, lang: str, bot: Bot):
    m = await members.active_membership(session, user.id, owner_only=True)
    uid = int(cb.data.split(":")[1])
    if not m or not await members.remove_staff(session, m.shop.id, uid):
        return await cb.answer()
    gone = await session.get(User, uid)
    try:
        await bot.send_message(gone.telegram_id, t("staff_removed_you", gone.language or "en", shop=esc(m.shop.name)))
    except Exception:
        pass
    text, kb = await _staff_view(session, m.shop, lang)
    await cb.message.edit_text(text, reply_markup=kb)
    await cb.answer(t("staff_removed", lang))


@router.callback_query(F.data == "s:leave")
async def cb_staff_leave(cb: CallbackQuery, session: AsyncSession, user: User, lang: str, bot: Bot):
    m = await members.get_membership(session, user.id)
    if not m or m.is_owner:
        return await cb.answer()
    await members.remove_staff(session, m.shop.id, user.id)
    owner = await session.get(User, m.shop.owner_id)
    try:
        await bot.send_message(owner.telegram_id, t("staff_left", owner.language or "en", name=esc(user.name)))
    except Exception:
        pass
    await cb.message.answer(t("staff_you_left", lang, shop=esc(m.shop.name)))
    await cb.answer()


def _link_kb(shop: Shop, is_owner: bool, lang: str):
    """Under the shop's QR code: the poster, and the advert website switch (owner only, once the website exists)."""
    kb = InlineKeyboardBuilder()
    kb.button(text=t("btn_poster", lang), url=poster.poster_url(shop))
    if url := catalog.website_shop_url(shop):
        kb.button(text=t("btn_web_page", lang), url=url)
    if is_owner and catalog.website_enabled():
        kb.button(text=t("btn_web_on" if shop.on_website else "btn_web_off", lang), callback_data="s:web")
    kb.adjust(1)
    return kb.as_markup()


@router.callback_query(F.data == "s:link")
async def cb_link(cb: CallbackQuery, session: AsyncSession, user: User, lang: str, bot: Bot):
    """The storefront link, as text to copy and as a QR code to print or show at a market stall."""
    m = await members.active_membership(session, user.id)
    if m:
        shop = m.shop
        link = catalog.shop_link((await bot.me()).username, shop.slug)
        caption = t("your_link", lang, link=link) + "\n\n" + t("qr_hint", lang)
        if m.is_owner and catalog.website_enabled():
            caption += "\n\n" + t("web_hint", lang)
        await cb.message.answer_photo(BufferedInputFile(poster.qr_png(link), f"{shop.slug}-qr.png"),
                                      caption=caption, reply_markup=_link_kb(shop, m.is_owner, lang))
    await cb.answer()


@router.callback_query(F.data == "s:web")
async def cb_web(cb: CallbackQuery, session: AsyncSession, user: User, lang: str):
    """The owner lists the shop on the advert website, or takes it off."""
    m = await members.active_membership(session, user.id)
    if not m or not m.is_owner or not catalog.website_enabled():
        return await cb.answer()
    m.shop.on_website = not m.shop.on_website
    await cb.message.edit_reply_markup(reply_markup=_link_kb(m.shop, True, lang))
    await cb.answer(t("web_now_on" if m.shop.on_website else "web_now_off", lang), show_alert=True)


@router.callback_query(F.data == "s:orders")
async def cb_orders(cb: CallbackQuery, session: AsyncSession, user: User, lang: str):
    shop = await _my_active_shop(session, user)
    if not shop:
        return await cb.answer(t("not_active", lang), show_alert=True)
    rows = await orders.list_shop_orders(session, shop.id)
    if not rows:
        await cb.message.answer(t("no_orders", lang))
    for o in rows:
        await cb.message.answer(order_text(o, await orders.get_items(session, o.id), lang),
                                reply_markup=seller_order_kb(o, lang))
    await cb.answer()


@router.callback_query(F.data.startswith("ostat:"))
async def cb_order_status(cb: CallbackQuery, session: AsyncSession, user: User, lang: str, bot: Bot):
    _, oid, new = cb.data.split(":")
    o = await orders.get_order(session, int(oid))
    shop = await _my_active_shop(session, user)
    allowed = o and shop and o.shop_id == shop.id and (
        orders.NEXT_STATUS.get(o.status) == new or (new == "cancelled" and o.status in orders.CANCELLABLE))
    if not allowed:
        return await cb.answer()
    await orders.set_status(session, o, new)
    items = await orders.get_items(session, o.id)
    await cb.message.edit_text(order_text(o, items, lang), reply_markup=seller_order_kb(o, lang))
    await cb.answer()
    await after_status_change(bot, session, o)


@router.callback_query(F.data.startswith("orefuse:"))
async def cb_order_refused(cb: CallbackQuery, session: AsyncSession, user: User, lang: str):
    """First tap: ask, because the buyer will have to pay first in this shop from now on."""
    o = await orders.get_order(session, int(cb.data.split(":")[1]))
    shop = await _my_active_shop(session, user)
    if not (o and shop and o.shop_id == shop.id and orders.can_refuse(o)):
        return await cb.answer()
    b = InlineKeyboardBuilder()
    b.button(text=t("btn_refused_yes", lang), callback_data=f"orefuse!:{o.id}")
    await cb.message.answer(t("refused_confirm", lang, code=o.code), reply_markup=b.as_markup())
    await cb.answer()


@router.callback_query(F.data.startswith("orefuse!:"))
async def cb_order_refused_yes(cb: CallbackQuery, session: AsyncSession, user: User, lang: str, bot: Bot):
    o = await orders.get_order(session, int(cb.data.split(":")[1]))
    shop = await _my_active_shop(session, user)
    if not (o and shop and o.shop_id == shop.id) or not await orders.mark_refused(session, o):
        return await cb.answer()
    items = await orders.get_items(session, o.id)
    await cb.message.edit_text(order_text(o, items, lang), reply_markup=seller_order_kb(o, lang))
    await cb.answer()
    await notify_buyer_status(bot, session, o)


@router.callback_query(F.data.startswith("codok:"))
async def cb_allow_cod(cb: CallbackQuery, session: AsyncSession, user: User, lang: str):
    o = await orders.get_order(session, int(cb.data.split(":")[1]))
    shop = await _my_active_shop(session, user)
    if not (o and shop and o.shop_id == shop.id):
        return await cb.answer()
    lifted = await orders.allow_cod(session, shop.id, o.buyer_id)
    await cb.answer(t("cod_allowed" if lifted else "cod_already_allowed", lang), show_alert=True)


def _products_view(products, lang: str):
    b = InlineKeyboardBuilder()
    for p in products:
        icon = t("hide", lang) if p.status == "active" else t("show", lang)
        b.button(text=f"{icon} · {p.title[:25]} · {etb(p.price_from)} ({p.total_stock})", callback_data=f"ptog:{p.id}")
    b.adjust(1)
    return b.as_markup()


@router.callback_query(F.data == "s:prods")
async def cb_products(cb: CallbackQuery, session: AsyncSession, user: User, lang: str):
    shop = await _my_active_shop(session, user)
    if not shop:
        return await cb.answer(t("not_active", lang), show_alert=True)
    products = await catalog.list_products(session, shop.id, include_hidden=True, limit=40)
    await cb.message.answer(t("my_products", lang), reply_markup=_products_view(products, lang))
    await cb.answer()


@router.callback_query(F.data.startswith("ptog:"))
async def cb_toggle(cb: CallbackQuery, session: AsyncSession, user: User, lang: str):
    shop = await _my_active_shop(session, user)
    p = await catalog.get_product(session, int(cb.data.split(":")[1]))
    if not (shop and p and p.shop_id == shop.id):
        return await cb.answer()
    p.status = "hidden" if p.status == "active" else "active"
    products = await catalog.list_products(session, shop.id, include_hidden=True, limit=40)
    await cb.message.edit_reply_markup(reply_markup=_products_view(products, lang))
    await cb.answer()


# ---------------- add product ----------------
@router.callback_query(F.data == "s:add")
async def cb_add_product(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, lang: str):
    shop = await _my_active_shop(session, user)
    if not shop:
        return await cb.answer(t("not_active", lang), show_alert=True)
    ok, used, limit = await plans.can_add_product(session, shop)
    if not ok:
        plan = await entitlements.effective_plan(session, shop)
        return await cb.answer(t("plan_limit", lang, plan=plan.name, limit=plans.limit_label(limit), used=used), show_alert=True)
    await state.set_state(AddProduct.photo)
    await cb.message.answer(t("send_photo", lang, max=photos.MAX_PHOTOS) + "\n(/cancel)")
    await cb.answer()


async def _ask_category(message: Message, state: FSMContext, session: AsyncSession, lang: str):
    b = InlineKeyboardBuilder()
    for c in await catalog.list_categories(session):
        b.button(text=catalog.cat_name(c, lang), callback_data=f"pcat:{c.id}")
    b.adjust(2)
    await state.set_state(AddProduct.category)
    await message.answer(t("ask_cat", lang), reply_markup=b.as_markup())


# The photos of an album arrive as separate updates that the dispatcher handles at the same time. Without this lock
# two handlers would read the same photo list from the FSM storage and one append would be lost.
_photo_locks: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)


def _done_kb(lang: str):
    b = InlineKeyboardBuilder()
    b.button(text=t("btn_photos_done", lang), callback_data="pdone")
    return b.as_markup()


@router.message(AddProduct.photo, F.photo)
async def add_photo(message: Message, state: FSMContext, lang: str):
    await collect_photo(message, state, lang)


async def collect_photo(message: Message, state: FSMContext, lang: str, imported: bool = False):
    """Add one photo to the product being created. With `imported` (a post forwarded from a channel) and no product
    started yet, this starts one; an album's other photos then arrive here too."""
    async with _photo_locks[message.from_user.id]:
        if imported and await state.get_state() is None:
            await state.set_state(AddProduct.photo)
            await state.set_data({"imported": True})
        d = await state.get_data()
        got = d.get("photos", [])
        if len(got) >= photos.MAX_PHOTOS:
            full = not d.get("full_told")
            await state.update_data(full_told=True)
            if full:
                await message.answer(t("photos_full", lang, max=photos.MAX_PHOTOS), reply_markup=_done_kb(lang))
            return
        group = message.media_group_id
        announce = group is None or group != d.get("group")  # an album is acknowledged once, not per photo
        upd = {"photos": [*got, message.photo[-1].file_id], "group": group}
        if message.caption and not d.get("caption"):
            upd["caption"] = message.caption
        await state.update_data(**upd)
    if announce:
        key = "import_started" if d.get("imported") else "photo_added"
        await message.answer(t(key, lang, max=photos.MAX_PHOTOS), reply_markup=_done_kb(lang))


@router.callback_query(AddProduct.photo, F.data == "pdone")
async def add_photos_done(cb: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str):
    d = await state.get_data()
    if not d.get("photos"):
        return await cb.answer(t("send_photo_first", lang), show_alert=True)
    await cb.answer()
    caption = d.get("caption") or ""
    parts = [x.strip() for x in caption.split("|")]
    if len(parts) == 3 and parts[0] and _num(parts[1]) and _num(parts[2], integer=True):  # "title | price | stock"
        await state.update_data(title=parts[0][:150], price=str(_num(parts[1])), stock=_num(parts[2], integer=True))
        return await _ask_condition(cb.message, state, lang)
    title, description = channels.split_caption(caption)
    if not title:
        await state.set_state(AddProduct.title)
        return await cb.message.answer(t("ask_title", lang))
    # a caption (typically a forwarded channel post): first line = title, the rest = description, price if it has one
    price = channels.find_price(caption)
    await state.update_data(title=title, description=description)
    if price is None:
        await state.set_state(AddProduct.price)
        return await cb.message.answer(t("import_ask_price", lang, title=esc(title)))
    await state.update_data(price=str(price))
    await state.set_state(AddProduct.stock)
    await cb.message.answer(t("import_ask_stock", lang, title=esc(title), price=etb(price)))


@router.message(AddProduct.photo)
async def add_photo_retry(message: Message, lang: str):
    await message.answer(t("send_photo", lang, max=photos.MAX_PHOTOS))


@router.message(AddProduct.title, F.text)
async def add_title(message: Message, state: FSMContext, lang: str):
    await state.update_data(title=message.text.strip()[:150])
    await state.set_state(AddProduct.price)
    await message.answer(t("ask_price", lang))


@router.message(AddProduct.price, F.text)
async def add_price(message: Message, state: FSMContext, lang: str):
    v = _num(message.text)
    if v is None:
        return await message.answer(t("bad_number", lang))
    await state.update_data(price=str(v))
    await state.set_state(AddProduct.stock)
    await message.answer(t("ask_stock", lang))


@router.message(AddProduct.stock, F.text)
async def add_stock(message: Message, state: FSMContext, session: AsyncSession, lang: str):
    v = _num(message.text, integer=True)
    if v is None:
        return await message.answer(t("bad_number", lang))
    await state.update_data(stock=v)
    await _ask_condition(message, state, lang)


async def _ask_condition(message: Message, state: FSMContext, lang: str):
    b = InlineKeyboardBuilder()
    for c in variants.CONDITIONS:
        b.button(text=t("cond_" + c, lang), callback_data=f"pcond:{c}")
    b.adjust(3)
    await state.set_state(AddProduct.condition)
    await message.answer(t("ask_condition", lang), reply_markup=b.as_markup())


@router.callback_query(AddProduct.condition, F.data.startswith("pcond:"))
async def add_condition(cb: CallbackQuery, state: FSMContext, lang: str):
    cond = cb.data.split(":")[1]
    if cond not in variants.CONDITIONS:
        return await cb.answer()
    await state.update_data(condition=cond)
    await state.set_state(AddProduct.brand)
    b = InlineKeyboardBuilder()
    b.button(text=t("btn_skip", lang), callback_data="pbrand_skip")
    await cb.message.answer(t("ask_brand", lang), reply_markup=b.as_markup())
    await cb.answer()


@router.message(AddProduct.brand, F.text)
async def add_brand(message: Message, state: FSMContext, session: AsyncSession, lang: str):
    await state.update_data(brand=" ".join(message.text.split())[:60])
    await _ask_category(message, state, session, lang)


@router.callback_query(AddProduct.brand, F.data == "pbrand_skip")
async def add_brand_skip(cb: CallbackQuery, state: FSMContext, session: AsyncSession, lang: str):
    await state.update_data(brand="")
    await cb.answer()
    await _ask_category(cb.message, state, session, lang)


@router.callback_query(AddProduct.category, F.data.startswith("pcat:"))
async def add_category(cb: CallbackQuery, state: FSMContext, session: AsyncSession, user: User, lang: str):
    d = await state.get_data()
    await state.clear()
    shop = await _my_active_shop(session, user)
    if not shop:
        return await cb.answer(t("not_active", lang), show_alert=True)
    ok, used, limit = await plans.can_add_product(session, shop)  # re-check: the limit could have been reached meanwhile
    if not ok:
        plan = await entitlements.effective_plan(session, shop)
        return await cb.answer(t("plan_limit", lang, plan=plan.name, limit=plans.limit_label(limit), used=used), show_alert=True)
    p = Product(shop_id=shop.id, category_id=int(cb.data.split(":")[1]), title=d["title"],
                description=d.get("description", ""),
                brand=d.get("brand", ""), condition=d.get("condition", "new"), options=[], attributes={},
                photos=[ProductPhoto(file_id=f, position=i) for i, f in enumerate(d["photos"])], variants=[])
    variants.set_single(p, Decimal(d["price"]), d["stock"])
    session.add(p)
    await session.flush()
    kb = None
    if await channels.get_channel(session, shop.id):  # offer to post it right away
        b = InlineKeyboardBuilder()
        b.button(text=t("btn_post_channel", lang), callback_data=f"chpost:{p.id}")
        kb = b.as_markup()
    await cb.message.answer(t("product_saved_more" if settings.webapp_url else "product_saved", lang), reply_markup=kb)
    await cb.answer()