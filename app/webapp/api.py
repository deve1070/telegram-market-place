"""JSON API + static page for the Telegram Mini App storefront.

Security model: every /api call (except public product photos) must carry Telegram's signed `initData` in the
X-Telegram-Init-Data header; it is verified with the bot token, so a caller can only ever act as the Telegram user
Telegram says they are. Prices, stock, zones and payment methods are ALWAYS re-checked on the server."""

import io
from decimal import Decimal, InvalidOperation
import logging
import time
from collections import OrderedDict, defaultdict, deque
from pathlib import Path

from aiohttp import web
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.handlers import payments as pay_h
from app.bot.handlers import reviews as reviews_h
from app.bot import delivery as delivery_tg
from app.bot.notify import notify_new_order
from app.core import localtime
from app.core.config import settings
from app.core.db import session_factory
from app.core.utils import esc, norm_phone
from app.i18n import LANGS, t
from app.models import (
    DeliveryZone,
    Order,
    Product,
    ProductPhoto,
    ProductVariant,
    Shop,
    ShopPaymentAccount,
    User,
)
from app.services import (
    addresses,
    alerts,
    cart,
    catalog,
    delivery,
    discounts,
    deals,
    distance,
    flash_sales,
    friends,
    insights,
    members,
    orders,
    plans,
    questions,
    reviews,
    search,
    shop_profile,
    social_proof,
)
from app.services import payments as pay_svc
from app.webapp.auth import validate_init_data
from app.webapp.keys import BOT_KEY, DP_KEY

log = logging.getLogger(__name__)
STATIC = Path(__file__).parent / "static"
PAGE = 24
MAX_ITEMS, MAX_QTY = 30, 20
PHOTO_CACHE_MAX, PHOTO_MAX_BYTES = 300, 6_000_000
_photo_cache: "OrderedDict[int, bytes]" = OrderedDict()  # photo id -> image bytes
_checkout_log: dict[int, deque] = defaultdict(deque)


class ApiError(Exception):
    def __init__(self, status: int, code: str, **extra):
        super().__init__(code)
        self.status, self.code, self.extra = status, code, extra


def authed(fn):
    """Verify initData, load/create the user, give the handler a DB session, commit on success."""

    async def wrapper(request: web.Request) -> web.Response:
        auth = validate_init_data(
            request.headers.get("X-Telegram-Init-Data", ""), settings.bot_token
        )
        if not auth:
            return web.json_response({"error": "unauthorized"}, status=401)
        tg = auth["user"]
        async with session_factory() as session:
            user = await session.scalar(
                select(User).where(User.telegram_id == tg["id"])
            )
            if user is None:
                name = " ".join(
                    x for x in (tg.get("first_name"), tg.get("last_name")) if x
                )
                user = User(telegram_id=tg["id"], name=name[:128])
                session.add(user)
                await session.flush()
            request["lang"] = user.language or (
                tg.get("language_code") if tg.get("language_code") in LANGS else "en"
            )
            try:
                resp = await fn(request, session, user)
            except ApiError as e:
                await session.rollback()
                return web.json_response({"error": e.code, **e.extra}, status=e.status)
            await session.commit()
            return resp

    return wrapper


async def _json(request: web.Request) -> dict:
    try:
        body = await request.json()
    except Exception:
        raise ApiError(400, "bad_json")
    if not isinstance(body, dict):
        raise ApiError(400, "bad_json")
    return body


def _int(value, code: str, lo: int = 1, hi: int = 10**9) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, str))
        or not str(value).lstrip("-").isdigit()
    ):
        raise ApiError(400, code)
    n = int(value)
    if not lo <= n <= hi:
        raise ApiError(400, code)
    return n


def _path_id(value: str, code: str) -> int:
    """An id inside the URL path: anything that isn't a positive integer simply doesn't exist (404)."""
    if not value.isdigit() or not 0 < int(value) < 10**9:
        raise ApiError(404, code)
    return int(value)


# ---------------- serializers ----------------
def shop_json(shop: Shop, featured: set[int]) -> dict:
    return {
        "id": shop.id,
        "slug": shop.slug,
        "name": shop.name,
        "city": shop.city,
        "description": shop.description or "",
        "verified": shop.verified,
        "featured": shop.id in featured,
        "rating": float(shop.rating_avg or 0),
        "rating_count": shop.rating_count,
        "logo": shop_image_url(shop, "logo"),
    }


async def shop_profile_json(session: AsyncSession, shop: Shop) -> dict:
    return {
        "cover": shop_image_url(shop, "cover"),
        "address": shop.address,
        "hours": shop.hours,
        "policy": shop.policy,
        "links": [{"kind": k, "url": u} for k, u in shop_profile.link_urls(shop)],
        "joined": shop.created_at.isoformat() + "Z" if shop.created_at else None,
        "delivered": await shop_profile.delivered_count(session, shop.id),
    }


def variant_json(v: ProductVariant) -> dict:
    return {
        "id": v.id,
        "values": v.option_values,
        "label": v.label,
        "price": float(v.price),
        "compare_at": float(v.compare_at_price) if v.compare_at_price and v.compare_at_price > v.price else None,
        "stock": v.stock,
    }


def product_json(p: Product, sold: int = 0) -> dict:
    """`price` is the lowest price (with `price_varies` when variants differ), `stock` the sum over variants. Only
    switched-on variants are listed; buyers pick one by its id. `sold`: [number, rounded down] or null (see
    social_proof)."""
    shown = social_proof.shown(sold)
    return {
        "id": p.id,
        "shop_id": p.shop_id,
        "title": p.title,
        "description": p.description or "",
        "brand": p.brand,
        "condition": p.condition,
        "attributes": p.attributes,
        "options": p.options,
        "variants": [variant_json(v) for v in p.active_variants],
        "price": float(p.price_from),
        "compare_at": float(p.compare_from) if p.compare_from else None,
        "price_varies": p.price_varies,
        "stock": p.total_stock,
        "photos": [ph.id for ph in p.photos],  # display order, first = cover; served by /api/photos/{id}
        "category_id": p.category_id,
        "sold": list(shown) if shown else None,
        "sale_ends": localtime.short(p.sale_ends_at) if p.sale_ends_at and flash_sales.on_sale(p) else None,
    }


async def _active_shop(session: AsyncSession, shop_id: int) -> Shop:
    shop = await session.get(Shop, shop_id)
    if not shop or shop.status != "active":
        raise ApiError(404, "shop_not_found")
    return shop


async def order_json(session: AsyncSession, o: Order) -> dict:
    shop = await session.get(Shop, o.shop_id)
    items = await orders.get_items(session, o.id)
    reviewed = (
        o.status == "delivered"
        and await reviews.get_for_order(session, o.id) is not None
    )
    return {
        "id": o.id,
        "code": o.code,
        "status": o.status,
        "payment_method": o.payment_method,
        "payment_status": o.payment_status,
        "subtotal": float(o.subtotal),
        "deal_discount": float(o.deal_discount),
        "discount": float(o.discount or 0),
        "discount_code": o.discount_code,
        "delivery_fee": float(o.delivery_fee or 0),
        "total": float(o.total),
        "delivery_zone": o.delivery_zone,
        "created_at": o.created_at.isoformat() + "Z",
        "shop": {"id": shop.id, "name": shop.name},
        "items": [
            {
                "title": i.title,
                "variant": i.variant_label,
                "qty": i.qty,
                "price": float(i.price),
            }
            for i in items
        ],
        "can_receive": o.status in orders.CONFIRMABLE,
        "can_report": o.status == "handed_over",  # "I didn't receive it"
        "can_review": await reviews.can_review(session, o) is None,
        "reviewed": reviewed,
        "awaiting_payment": o.status == "awaiting_payment"
        and o.payment_status == "awaiting",
    }


# ---------------- pages & photos ----------------
async def page(request: web.Request) -> web.StreamResponse:
    return web.FileResponse(
        STATIC / "index.html", headers={"Cache-Control": "no-store"}
    )


def forget_photos(product: Product) -> None:
    """Drop a product's cached photos, so a hidden product (or a removed photo) stops being served at once."""
    for ph in product.photos:
        _photo_cache.pop(ph.id, None)


async def photo(request: web.Request) -> web.Response:
    """Product photos are public marketplace content. Only photos of ACTIVE products of ACTIVE shops are served,
    looked up by photo id (never by a caller-supplied Telegram file_id)."""
    try:
        pid = int(request.match_info["phid"])
    except ValueError:
        raise web.HTTPNotFound()
    if pid in _photo_cache:
        return await _telegram_image(request, pid, "")
    async with session_factory() as s:
        file_id = await s.scalar(
            select(ProductPhoto.file_id)
            .join(Product, Product.id == ProductPhoto.product_id)
            .join(Shop, Shop.id == Product.shop_id)
            .where(
                ProductPhoto.id == pid,
                Product.status == "active",
                Shop.status == "active",
            )
        )
    if not file_id:
        raise web.HTTPNotFound()
    return await _telegram_image(request, pid, file_id)


async def _telegram_image(request: web.Request, cache_key, file_id: str) -> web.Response:
    """Download a picture from Telegram (or the cache) and send it. The caller has already checked it may be shown."""
    headers = {"Cache-Control": "public, max-age=86400"}
    if cache_key in _photo_cache:
        _photo_cache.move_to_end(cache_key)
        return web.Response(body=_photo_cache[cache_key], content_type="image/jpeg", headers=headers)
    buf = io.BytesIO()
    try:
        await request.app[BOT_KEY].download(file_id, destination=buf)
    except Exception:
        log.warning("download failed for image %s", cache_key, exc_info=True)
        raise web.HTTPBadGateway()
    data = buf.getvalue()
    if not data or len(data) > PHOTO_MAX_BYTES:
        raise web.HTTPBadGateway()
    _photo_cache[cache_key] = data
    while len(_photo_cache) > PHOTO_CACHE_MAX:
        _photo_cache.popitem(last=False)
    return web.Response(body=data, content_type="image/jpeg", headers=headers)


SHOP_IMAGES = {"logo": "logo_file_id", "cover": "cover_file_id"}


def shop_image_url(shop: Shop, kind: str) -> str | None:
    """The address changes whenever the picture does (?v=), so browsers never keep showing an old logo."""
    fid = getattr(shop, SHOP_IMAGES[kind])
    return f"/api/shops/{shop.id}/{kind}?v={fid[-12:]}" if fid else None


async def shop_image(request: web.Request) -> web.Response:
    """A shop's logo or cover. Shown only while the shop is active; the check runs before the cache is used, so a
    suspended shop's pictures stop at once."""
    kind = request.match_info["kind"]
    if kind not in SHOP_IMAGES or not request.match_info["sid"].isdigit():
        raise web.HTTPNotFound()
    async with session_factory() as s:
        shop = await s.get(Shop, int(request.match_info["sid"]))
    file_id = getattr(shop, SHOP_IMAGES[kind]) if shop and shop.status == "active" else None
    if not file_id:
        raise web.HTTPNotFound()
    return await _telegram_image(request, ("shop", file_id), file_id)


# ---------------- browsing ----------------
@authed
async def me(request, session, user):
    m = await members.active_membership(session, user.id)
    return web.json_response(
        {
            "id": user.id,
            "name": user.name,
            "phone": user.phone,
            "language": request["lang"],
            "is_seller": m is not None,
            "seller_role": m.role if m else None,  # owner | staff
        }
    )


@authed
async def set_lang(request, session, user):
    body = await _json(request)
    if body.get("language") not in LANGS:
        raise ApiError(400, "language")
    user.language = body["language"]
    return web.json_response({"ok": True})


@authed
async def list_shops(request, session, user):
    featured = await plans.featured_ids(session)
    shops = await catalog.list_active_shops(session, featured)
    return web.json_response({"shops": [shop_json(s, featured) for s in shops]})


@authed
async def shop_detail(request, session, user):
    shop = await _active_shop(
        session, _path_id(request.match_info["sid"], "shop_not_found")
    )
    featured = await plans.featured_ids(session)
    cats = await catalog.shop_categories(session, shop.id)
    accounts = await pay_svc.list_accounts(session, shop.id)
    cod_blocked = await orders.cod_blocked(session, shop.id, user.id)
    mine = await friends.my_code(session, shop.id, user.id)
    return web.json_response(
        {
            "shop": shop_json(shop, featured),
            "profile": await shop_profile_json(session, shop),
            "categories": [
                {"id": c.id, "name": catalog.cat_name(c, request["lang"])} for c in cats
            ],
            "zones": [
                {"id": z.id, "name": z.name, "fee": float(z.fee)}
                for z in await delivery.list_zones(session, shop.id)
            ],
            "free_delivery_over": float(shop.free_delivery_over) if shop.free_delivery_over is not None else None,
            "deals": [{"min_qty": d.min_qty, "percent": d.percent} for d in await deals.tiers(session, shop)],
            "my_code": mine.code if mine else None,  # a personal code (invite a friend) checkout fills in
            "can_invite": await friends.can_invite(session, shop, user),
            "friend_reward": friends.reward_label(shop) if shop.friend_reward_value is not None else None,
            "by_distance": distance.enabled(shop),  # a buyer pin is then priced by distance, without a zone
            "methods": {
                # a buyer who refused a cash-on-delivery order here must pay first in this shop
                "cod": shop.accept_cod and not cod_blocked,
                "cod_blocked": shop.accept_cod and cod_blocked,
                "accounts": [
                    {"id": a.id, "label": pay_svc.account_label(a)} for a in accounts
                ],
            },
        }
    )


@authed
async def shop_products(request, session, user):
    shop = await _active_shop(
        session, _path_id(request.match_info["sid"], "shop_not_found")
    )
    cat = request.query.get("cat")
    found = await search.find(
        session, request.query.get("q", ""), shop_id=shop.id,
        category_id=_int(cat, "bad_category") if cat else None,
        page=_int(request.query.get("page", "0"), "bad_page", 0, 1000), size=PAGE, record_miss=True,
    )
    rows, more = [p for p, _s in found.items], found.more
    sold = await social_proof.sold_counts(session, [p.id for p in rows])
    return web.json_response(
        {"items": [product_json(p, sold.get(p.id, 0)) for p in rows], "has_more": more}
    )


@authed
async def product_detail(request, session, user):
    p = await session.get(
        Product, _path_id(request.match_info["pid"], "product_not_found")
    )
    if not p or p.status != "active":
        raise ApiError(404, "product_not_found")
    await _active_shop(session, p.shop_id)
    sold = await social_proof.sold_counts(session, [p.id])
    return web.json_response({"product": product_json(p, sold.get(p.id, 0))})


@authed
async def shop_reviews(request, session, user):
    shop = await _active_shop(
        session, _path_id(request.match_info["sid"], "shop_not_found")
    )
    rows = await reviews.list_reviews(session, shop.id, 10)
    return web.json_response(
        {
            "reviews": [
                {
                    "rating": r.rating,
                    "comment": r.comment,
                    "name": (u.name or "").split(" ")[0],
                    "created_at": r.created_at.isoformat() + "Z",
                }
                for r, u in rows
            ]
        }
    )


# ---------------- checkout ----------------
def _rate_limit(user_id: int) -> None:
    now, window = time.monotonic(), _checkout_log[user_id]
    while window and now - window[0] > 60:
        window.popleft()
    if len(window) >= 5:
        raise ApiError(429, "too_many_requests")
    window.append(now)


@authed
async def checkout(request, session, user):
    _rate_limit(user.id)
    body = await _json(request)
    shop = await _active_shop(session, _int(body.get("shop_id"), "shop_not_found"))
    raw_items = body.get("items")
    if not isinstance(raw_items, list) or not 1 <= len(raw_items) <= MAX_ITEMS:
        raise ApiError(400, "items")
    wanted: dict[int, int] = {}  # variant id -> quantity
    for it in raw_items:
        if not isinstance(it, dict):
            raise ApiError(400, "items")
        vid = _int(it.get("variant_id"), "items")
        wanted[vid] = wanted.get(vid, 0) + _int(it.get("qty"), "items", 1, MAX_QTY)
    phone = norm_phone(str(body.get("phone", "")))
    if not phone:
        raise ApiError(400, "phone")
    address = str(body.get("address", "")).strip()[:300]
    if not address:
        raise ApiError(400, "address")
    lat, lng = body.get("lat"), body.get("lng")
    if lat is not None or lng is not None:
        try:
            lat, lng = float(lat), float(lng)
        except (TypeError, ValueError):
            raise ApiError(400, "location")
        if not (-90 <= lat <= 90 and -180 <= lng <= 180):
            raise ApiError(400, "location")

    method = body.get("method")
    account = None
    if method != "cod":
        account = await session.get(ShopPaymentAccount, _int(method, "method"))
        if not account or account.shop_id != shop.id or not account.active:
            raise ApiError(400, "method")
    zone = None
    if body.get("zone_id") is not None:
        zone = await session.get(DeliveryZone, _int(body["zone_id"], "zone"))

    # rebuild the server-side cart from the request so price/stock/shop rules are the same as in the chat flow
    await cart.clear(session, user.id)
    for vid, qty in wanted.items():
        variant = await session.get(ProductVariant, vid)
        if not variant or variant.product.shop_id != shop.id:
            raise ApiError(400, "items")
        for _ in range(qty):
            ok, _reset = await cart.add(session, user.id, variant)
            if not ok:
                name = variant.product.title
                raise ApiError(409, "stock", product=f"{name} ({variant.label})" if variant.label else name)
    user.phone = phone
    try:
        order = await orders.place_order(
            session, user, phone, address, lat, lng, account, zone,
            str(body.get("discount_code") or "").strip() or None,
        )
    except orders.TooFar as e:
        raise ApiError(409, "too_far", km=e.km, max_km=e.max_km)
    except orders.BadDiscount as e:
        raise ApiError(409, "code_" + e.reason, minimum=float(e.minimum) if e.minimum is not None else None)
    except orders.OutOfStock as e:
        raise ApiError(409, "stock", product=str(e))
    except orders.BadPaymentMethod:
        raise ApiError(400, "method")
    except orders.CodNotAllowed:
        raise ApiError(409, "cod_blocked")
    except orders.BadDeliveryZone:
        raise ApiError(400, "zone")
    except orders.ShopUnavailable:
        raise ApiError(410, "shop_unavailable")
    saved = None
    if body.get("save_address", True) is not False:
        saved, _created = await addresses.save_address(session, user, address, lat, lng)
    await session.commit()  # the order exists before anyone is notified about it

    bot, lang = request.app[BOT_KEY], request["lang"]
    try:
        if account is None:
            await bot.send_message(
                user.telegram_id, t("order_placed", lang, code=order.code)
            )
            await notify_new_order(bot, session, order)
        else:
            state = request.app[DP_KEY].fsm.get_context(
                bot, chat_id=user.telegram_id, user_id=user.telegram_id
            )
            await pay_h.push_instructions(
                bot, user.telegram_id, state, order, account, lang
            )
    except Exception:
        log.warning(
            "order %s saved but a notification failed", order.code, exc_info=True
        )
    return web.json_response(
        {
            "ok": True,
            "next": "cod" if account is None else "pay",
            "address_saved": saved is not None,
            "order": {"id": order.id, "code": order.code, "total": float(order.total)},
        }
    )


# ---------------- saved addresses ----------------
def address_json(a) -> dict:
    return {
        "id": a.id,
        "address": a.address,
        "lat": a.lat,
        "lng": a.lng,
        "has_pin": a.lat is not None,
        "is_default": a.is_default,
    }


@authed
async def my_addresses(request, session, user):
    return web.json_response(
        {
            "addresses": [
                address_json(a)
                for a in await addresses.list_addresses(session, user.id)
            ]
        }
    )


@authed
async def delete_address(request, session, user):
    if not await addresses.delete_address(
        session, user, _path_id(request.match_info["aid"], "address_not_found")
    ):
        raise ApiError(404, "address_not_found")
    return web.json_response(
        {
            "ok": True,
            "addresses": [
                address_json(a)
                for a in await addresses.list_addresses(session, user.id)
            ],
        }
    )


# ---------------- orders ----------------
async def _my_order(session: AsyncSession, user: User, oid: str) -> Order:
    o = await orders.get_order(session, _path_id(oid, "order_not_found"))
    if not o or o.buyer_id != user.id:
        raise ApiError(404, "order_not_found")
    return o


@authed
async def my_orders(request, session, user):
    rows = await orders.list_buyer_orders(session, user.id, 20)
    return web.json_response({"orders": [await order_json(session, o) for o in rows]})


@authed
async def order_received(request, session, user):
    o = await _my_order(session, user, request.match_info["oid"])
    if o.status not in orders.CONFIRMABLE:
        raise ApiError(409, "bad_state")
    await orders.confirm(session, o, "buyer")
    await session.commit()
    await delivery_tg.after_confirmed(request.app[BOT_KEY], session, o, rate_in_chat=False)
    return web.json_response({"ok": True})


@authed
async def order_not_received(request, session, user):
    """The buyer says a reported delivery did not arrive: the shop is told and must deliver or cancel."""
    o = await _my_order(session, user, request.match_info["oid"])
    if not await orders.report_problem(session, o):
        raise ApiError(409, "bad_state")
    await session.commit()
    await delivery_tg.after_problem(request.app[BOT_KEY], session, o)
    return web.json_response({"ok": True})


@authed
async def order_review(request, session, user):
    o = await _my_order(session, user, request.match_info["oid"])
    body = await _json(request)
    rating = _int(body.get("rating"), "rating", 1, 5)
    comment = str(body.get("comment") or "").strip()[:300] or None
    review = await reviews.add_review(session, o, rating, comment)
    if review is None:
        raise ApiError(409, "bad_state")
    await session.commit()
    bot = request.app[BOT_KEY]
    await reviews_h._notify_seller(
        bot, session, o, "review_new_seller", stars=reviews.stars(rating)
    )
    if comment:
        await reviews_h._notify_seller(
            bot, session, o, "review_comment_seller", comment=esc(comment)
        )
    return web.json_response({"ok": True})


@authed
async def order_cancel(request, session, user):
    o = await _my_order(session, user, request.match_info["oid"])
    if not (o.status == "awaiting_payment" and o.payment_status == "awaiting"):
        raise ApiError(409, "bad_state")
    await orders.set_status(session, o, "cancelled")
    o.payment_status = "expired"
    return web.json_response({"ok": True})


@authed
async def order_pay(request, session, user):
    """Re-send the payment instructions in the chat and wait there for the reference/screenshot."""
    o = await _my_order(session, user, request.match_info["oid"])
    if not (o.status == "awaiting_payment" and o.payment_status == "awaiting"):
        raise ApiError(409, "bad_state")
    account = await session.get(ShopPaymentAccount, o.payment_account_id)
    bot = request.app[BOT_KEY]
    state = request.app[DP_KEY].fsm.get_context(
        bot, chat_id=user.telegram_id, user_id=user.telegram_id
    )
    await pay_h.push_instructions(
        bot, user.telegram_id, state, o, account, request["lang"]
    )
    return web.json_response({"ok": True})


# ---------------- the shared cart, and back-in-stock alerts ----------------
async def _cart_json(session: AsyncSession, user: User) -> dict:
    rows = await cart.get_items(session, user.id)
    shop = await session.get(Shop, rows[0][2].shop_id) if rows else None
    return {
        "shop_id": shop.id if shop else None,
        "shop_name": shop.name if shop else "",
        "items": [
            {"vid": v.id, "pid": p.id, "title": p.title, "label": v.label, "price": float(v.price), "qty": c.qty,
             "stock": v.stock, "photo": p.photos[0].id if p.photos else None}
            for c, v, p in rows
        ],
    }


@authed
async def product_view(request, session, user):
    """The app opened a product page (for the seller's "most viewed")."""
    p = await catalog.visible_product(session, _path_id(request.match_info["pid"], "product_not_found"))
    if p:
        await insights.count_view(session, p.id, user.id)
    return web.json_response({"ok": True})


@authed
async def get_cart(request, session, user):
    """The user's cart, shared with the chat: the Mini App shows this one."""
    return web.json_response(await _cart_json(session, user))


@authed
async def put_cart(request, session, user):
    """The Mini App saves its cart after each change: {"items": [{"variant_id", "qty"}]}. The answer is the cart as
    stored (quantities capped at the stock, unavailable lines dropped)."""
    raw = (await _json(request)).get("items")
    if not isinstance(raw, list) or len(raw) > MAX_ITEMS:
        raise ApiError(400, "items")
    lines = []
    for it in raw:
        if not isinstance(it, dict):
            raise ApiError(400, "items")
        v = await session.get(ProductVariant, _int(it.get("variant_id"), "items"))
        if v:
            lines.append((v, _int(it.get("qty"), "items", 1, MAX_QTY)))
    await cart.replace(session, user.id, lines)
    return web.json_response(await _cart_json(session, user))


@authed
async def stock_alert(request, session, user):
    v = await session.get(ProductVariant, _int((await _json(request)).get("variant_id"), "variant_not_found"))
    if not v or not v.active or not await catalog.visible_product(session, v.product_id):
        raise ApiError(404, "variant_not_found")
    if not await alerts.request_alert(session, user, v):
        raise ApiError(409, "in_stock")
    return web.json_response({"ok": True})


# ---------------- distance-based delivery ----------------
@authed
async def delivery_quote(request, session, user):
    """The delivery fee for a pin, for the checkout to show: {"km", "fee"}; checkout computes it again."""
    shop = await _active_shop(session, _path_id(request.match_info["sid"], "shop_not_found"))
    try:
        lat, lng = float(request.query["lat"]), float(request.query["lng"])
    except (KeyError, ValueError):
        raise ApiError(400, "location")
    try:
        q = distance.quote(shop, lat, lng)
    except distance.TooFar as e:
        raise ApiError(409, "too_far", km=e.km, max_km=e.max_km)
    if q is None:
        raise ApiError(409, "no_distance_pricing")
    return web.json_response({"km": q[0], "fee": float(q[1])})


# ---------------- quantity deals and discount codes ----------------
@authed
async def price_preview(request, session, user):
    """What the quantity deal and a code (optional) take off `qty` items worth `subtotal`, for the checkout to
    show. Placing the order works it out again with deals.items_price."""
    shop = await _active_shop(session, _path_id(request.match_info["sid"], "shop_not_found"))
    try:
        subtotal = Decimal(str(request.query.get("subtotal", "0")))
    except InvalidOperation:
        raise ApiError(400, "subtotal")
    qty = _int(request.query.get("qty", "0"), "qty", 0, 10000)
    try:
        p = await deals.items_price(session, shop, subtotal, qty, request.query.get("code") or None, user.id)
    except discounts.BadCode as e:
        raise ApiError(409, "code_" + e.reason, minimum=float(e.minimum) if e.minimum is not None else None)
    return web.json_response({"deal_percent": p.deal.percent if p.deal else None, "deal": float(p.deal_off),
                              "code": p.code.code if p.code else None, "discount": float(p.code_off)})


# ---------------- invite a friend ----------------
@authed
async def friend_invite(request, session, user):
    """The buyer's personal invite link for this shop, and the text to share it with."""
    shop = await _active_shop(session, _path_id(request.match_info["sid"], "shop_not_found"))
    if not await friends.can_invite(session, shop, user):
        raise ApiError(403, "friend_not_allowed")
    link = await friends.invite_link(session, shop, user, (await request.app[BOT_KEY].me()).username)
    await session.commit()
    reward = friends.reward_label(shop)
    return web.json_response({"link": link, "reward": reward,
                              "text": t("friend_share_text", request["lang"], shop=shop.name, reward=reward)})


# ---------------- ask the seller ----------------
@authed
async def ask_seller(request, session, user):
    """The buyer's question goes to the shop's members in Telegram; answers arrive in the buyer's bot chat."""
    body = await _json(request)
    p = await catalog.visible_product(session, _int(body.get("product_id"), "product_not_found"))
    if not p:
        raise ApiError(404, "product_not_found")
    if await members.is_member(session, p.shop_id, user.id):
        raise ApiError(409, "own_shop")
    shop = await session.get(Shop, p.shop_id)
    try:
        await questions.buyer_writes(request.app[BOT_KEY], session, user, shop, str(body.get("text") or ""), p)
    except questions.Refused as e:
        raise ApiError(409 if e.code != "empty" else 400, "q_" + e.code)
    return web.json_response({"ok": True})


def register(app: web.Application) -> None:
    r = app.router
    r.add_get("/app", page)
    r.add_get("/app/", page)
    r.add_get("/api/photos/{phid}", photo)
    r.add_get("/api/shops/{sid}/{kind:logo|cover}", shop_image)
    r.add_get("/api/me", me)
    r.add_post("/api/lang", set_lang)
    r.add_get("/api/shops", list_shops)
    r.add_get("/api/shops/{sid}", shop_detail)
    r.add_get("/api/shops/{sid}/products", shop_products)
    r.add_get("/api/shops/{sid}/reviews", shop_reviews)
    r.add_get("/api/products/{pid}", product_detail)
    r.add_post("/api/checkout", checkout)
    r.add_post("/api/questions", ask_seller)
    r.add_get("/api/cart", get_cart)
    r.add_post("/api/products/{pid}/view", product_view)
    r.add_put("/api/cart", put_cart)
    r.add_post("/api/stock-alerts", stock_alert)
    r.add_get("/api/shops/{sid}/price", price_preview)
    r.add_post("/api/shops/{sid}/invite", friend_invite)
    r.add_get("/api/shops/{sid}/delivery-quote", delivery_quote)
    r.add_get("/api/addresses", my_addresses)
    r.add_delete("/api/addresses/{aid}", delete_address)
    r.add_get("/api/orders", my_orders)
    r.add_post("/api/orders/{oid}/received", order_received)
    r.add_post("/api/orders/{oid}/not-received", order_not_received)
    r.add_post("/api/orders/{oid}/review", order_review)
    r.add_post("/api/orders/{oid}/cancel", order_cancel)
    r.add_post("/api/orders/{oid}/pay", order_pay)
