"""Seller dashboard API for the Mini App. Same login as the buyer API (signed Telegram initData); in addition every
endpoint requires that the caller OWNS an active shop, and that shop is always derived on the server from the caller,
never taken from the request, so one seller can never see or change another seller's data."""

import io
import logging
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

from aiogram.types import BufferedInputFile
from aiohttp import web
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot import dispatch as dispatch_tg
from app.bot.notify import notify_buyer_payment_decision, notify_buyer_status
from app.core.utils import norm_phone
from app.models import (
    Category,
    DiscountCode,
    DeliveryZone,
    Order,
    Payment,
    Product,
    Shop,
    ShopPaymentAccount,
    User,
)
from app.payments.base import PROVIDERS
from app.core import localtime
from app.core.config import settings
from app.services import broadcasts, deals, dispatch, entitlements, flash_sales, friends, poster
from app.services import (
    catalog,
    channels,
    courier,
    delivery,
    discounts,
    insights,
    members,
    orders,
    photos,
    plans,
    shop_profile,
    variants,
)
from app.services import payments as pay_svc
from app.webapp import api as base
from app.webapp.api import ApiError, _int, _json, _path_id, authed
from app.webapp.keys import BOT_KEY

log = logging.getLogger(__name__)
PAGE = 20
MAX_UPLOAD = 5_000_000
MAX_PRICE, MAX_STOCK = Decimal("10000000"), 100_000
_upload_log: dict[int, list[float]] = {}


def _seller(fn, owner_only: bool):
    @authed
    async def wrapper(request: web.Request, session: AsyncSession, user: User):
        m = await members.get_membership(session, user.id)
        if not m or m.shop.status != "active":
            raise ApiError(403, "not_a_seller")
        if owner_only and not m.is_owner:
            raise ApiError(403, "owner_only")
        request["role"] = m.role
        return await fn(request, session, user, m.shop)

    return wrapper


def seller(fn):
    """authed + 'caller works for an active shop' (owner or staff). The handler gets (request, session, user, shop)."""
    return _seller(fn, owner_only=False)


def owner(fn):
    """Like seller, but only the shop's owner: money, plan, staff and shop settings."""
    return _seller(fn, owner_only=True)


# ---------------- validation ----------------
def _text(value, code: str, lo: int, hi: int) -> str:
    s = (
        str(value).strip()
        if isinstance(value, (str, int, float)) and not isinstance(value, bool)
        else ""
    )
    if not lo <= len(s) <= hi:
        raise ApiError(400, code)
    return s


def _money(
    value, code: str, allow_zero: bool = False, hi: Decimal = MAX_PRICE
) -> Decimal:
    try:
        v = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ApiError(400, code)
    if not v.is_finite() or v < 0 or (v == 0 and not allow_zero) or v > hi:
        raise ApiError(400, code)
    return v.quantize(Decimal("0.01"))


def _stock(value) -> int:
    return _int(value, "stock", 0, MAX_STOCK)


async def _category(session: AsyncSession, value) -> int | None:
    if value in (None, ""):
        return None
    cid = _int(value, "category")
    if not await session.get(Category, cid):
        raise ApiError(400, "category")
    return cid


# ---------------- serializers ----------------
def product_json(p: Product) -> dict:
    """The buyer view plus status, and every variant (switched-off ones too) with its SKU and on/off state."""
    return {
        **base.product_json(p),
        "status": p.status,
        "variants": [
            {**base.variant_json(v), "sku": v.sku, "active": v.active}
            for v in p.variants
        ],
        # local time, as a datetime-local input takes it
        "sale_ends_at": localtime.to_local(p.sale_ends_at).strftime("%Y-%m-%dT%H:%M") if p.sale_ends_at else None,
    }


MAX_VARIANT_ROWS = variants.MAX_VALUES**variants.MAX_OPTIONS


def _variant_rows(raw) -> list[dict]:
    """Parse the seller's variant table; the combination rules are checked by variants.set_variants."""
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_VARIANT_ROWS:
        raise ApiError(400, "variants")
    rows = []
    for r in raw:
        if not isinstance(r, dict) or not isinstance(r.get("values", {}), dict):
            raise ApiError(400, "variants")
        active = r.get("active", True)
        if not isinstance(active, bool):
            raise ApiError(400, "variants")
        rows.append(
            {
                "values": {
                    str(k): " ".join(str(v).split()) for k, v in r.get("values", {}).items()
                },
                "price": _money(r.get("price"), "price"),
                "stock": _stock(r.get("stock", 0)),
                "sku": str(r.get("sku") or "").strip()[:40],
                "active": active,
                # optional earlier price for a sale, shown crossed out; empty = not on sale
                "compare_at": None if r.get("compare_at") in (None, "") else _money(r["compare_at"], "compare_at"),
            }
        )
    return rows


async def _apply_sale_end(session: AsyncSession, shop: Shop, p: Product, b: dict) -> None:
    """"sale_ends_at": "2026-12-25T20:00" in local time ends the flash sale then; "" or null: no end time."""
    if "sale_ends_at" in b:
        raw = b["sale_ends_at"]
        if raw in (None, ""):
            ends = None
        else:
            try:
                ends = localtime.from_local(datetime.strptime(str(raw)[:16], "%Y-%m-%dT%H:%M"))
            except ValueError:
                raise ApiError(400, "sale_ends_at")
            await _require(session, shop, "promotions")
        try:
            flash_sales.set_end(p, ends)
        except flash_sales.Invalid:
            raise ApiError(400, "sale_ends_at")
    flash_sales.keep_consistent(p)


def _sets_sale(b: dict) -> bool:
    return any(isinstance(r, dict) and r.get("compare_at") not in (None, "") for r in b.get("variants") or [])


async def _require(session: AsyncSession, shop: Shop, feature: str) -> None:
    try:
        await entitlements.require(session, shop, feature)
    except entitlements.NotInPlan as e:
        raise ApiError(402, "plan_" + feature, plan=e.plan.name)


def _apply_details(p: Product, b: dict) -> None:
    """brand, condition, details (attributes), options + variants: whichever the body contains."""
    try:
        if "brand" in b:
            p.brand = " ".join(str(b["brand"] or "").split())[:60]
        if "condition" in b:
            p.condition = variants.clean_condition(b["condition"])
        if "attributes" in b:
            p.attributes = variants.clean_attributes(b["attributes"])
        if "options" in b or "variants" in b:  # they only make sense together
            options = variants.clean_options(b.get("options"))
            variants.set_variants(p, options, _variant_rows(b.get("variants")))
    except variants.Invalid as e:
        raise ApiError(400, e.code)


async def order_json(session: AsyncSession, o: Order) -> dict:
    buyer = await session.get(User, o.buyer_id)
    items = await orders.get_items(session, o.id)
    pending = None
    if o.payment_status == "review":
        p = await session.scalar(
            select(Payment)
            .where(Payment.order_id == o.id, Payment.status == "pending_seller")
            .order_by(Payment.id.desc())
            .limit(1)
        )
        if p:
            pending = {
                "id": p.id,
                "provider": PROVIDERS[p.provider].label,
                "reference": p.reference,
                "has_screenshot": bool(p.screenshot_file_id),
                "reason": p.reason or "",
            }
    return {
        "id": o.id,
        "code": o.code,
        "status": o.status,
        "payment_method": o.payment_method,
        "payment_status": o.payment_status,
        "payment_label": PROVIDERS[o.payment_method].label
        if o.payment_method in PROVIDERS
        else None,
        "subtotal": float(o.subtotal),
        "deal_discount": float(o.deal_discount),
        "discount": float(o.discount or 0),
        "discount_code": o.discount_code,
        "delivery_fee": float(o.delivery_fee or 0),
        "total": float(o.total),
        "delivery_zone": o.delivery_zone,
        "created_at": o.created_at.isoformat() + "Z",
        "address": o.address_text,
        "phone": o.phone,
        "lat": o.lat,
        "lng": o.lng,
        "buyer": (buyer.name or "").split(" ")[0],
        "items": [
            {
                "title": i.title,
                "variant": i.variant_label,
                "qty": i.qty,
                "price": float(i.price),
            }
            for i in items
        ],
        "next_status": orders.NEXT_STATUS.get(o.status),
        "can_cancel": o.status in orders.CANCELLABLE and o.status != "awaiting_payment",
        "can_refuse": o.status == "shipped" and orders.can_refuse(o),
        "pending_payment": pending,
        # the shop's courier who accepted it (first name), and whether it can be offered to the couriers now
        "courier": ((await session.get(User, o.courier_id)).name or "").split(" ")[0] if o.courier_id else None,
        "courier_waiting": o.courier_id is None and o.courier_offered_at is not None and o.status in dispatch.OFFERABLE,
        "can_find_courier": dispatch.can_offer(o),
    }


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ---------------- overview ----------------
@seller
async def overview(request, session, user, shop):
    async def count(*where):
        return (
            await session.scalar(
                select(func.count())
                .select_from(Order)
                .where(Order.shop_id == shop.id, *where)
            )
            or 0
        )

    eat_midnight = localtime.local_midnight_utc()  # Ethiopian "today"
    live = Order.status.notin_(["cancelled", "awaiting_payment"])
    sales = (
        await session.scalar(
            select(func.coalesce(func.sum(Order.total), 0)).where(
                Order.shop_id == shop.id,
                Order.status == "delivered",
                Order.created_at >= _now() - timedelta(days=30),
            )
        )
        or 0
    )
    to_confirm = (
        await session.scalar(
            select(func.count())
            .select_from(Payment)
            .join(Order, Order.id == Payment.order_id)
            .where(Order.shop_id == shop.id, Payment.status == "pending_seller")
        )
        or 0
    )
    plan = await entitlements.effective_plan(session, shop)
    used, limit = await plans.product_quota(session, shop)
    return web.json_response(
        {
            "shop": {
                "id": shop.id,
                "name": shop.name,
                "slug": shop.slug,
                "verified": shop.verified,
                "rating": float(shop.rating_avg or 0),
                "rating_count": shop.rating_count,
                "accept_cod": shop.accept_cod,
            },
            "plan": {
                "name": plan.name,
                "until": shop.plan_expires_at.isoformat() + "Z"
                if entitlements.is_paid_active(shop)
                else None,
                "products_used": used,
                "products_limit": limit,
                "unlimited": limit >= plans.UNLIMITED,
            },
            "todo": {
                "new": await count(Order.status == "placed"),
                "pack": await count(Order.status.in_(["accepted", "packed"])),
                "shipped": await count(Order.status == "shipped"),
                "payments": to_confirm,
                "disputes": await count(Order.payment_status == "disputed"),
            },
            "stats": {
                "today": await count(live, Order.created_at >= eat_midnight),
                "week": await count(
                    live, Order.created_at >= _now() - timedelta(days=7)
                ),
                "sales_30d": float(sales),
                "delivered": await count(Order.status == "delivered"),
            },
        }
    )


# ---------------- orders ----------------
FILTERS = {
    "todo": lambda: Order.status.in_(["placed", "accepted", "packed"]),
    "shipped": lambda: Order.status == "shipped",
    "payment": lambda: Order.payment_status == "review",
    "done": lambda: Order.status.in_(["delivered", "cancelled", "refused"]),
    "all": lambda: Order.id > 0,
}


@seller
async def list_orders(request, session, user, shop):
    flt = request.query.get("filter", "todo")
    if flt not in FILTERS:
        raise ApiError(400, "filter")
    page = _int(request.query.get("page", "0"), "bad_page", 0, 1000)
    rows = (
        await session.scalars(
            select(Order)
            .where(Order.shop_id == shop.id, FILTERS[flt]())
            .order_by(Order.id.desc())
            .limit(PAGE + 1)
            .offset(page * PAGE)
        )
    ).all()
    return web.json_response(
        {
            "orders": [await order_json(session, o) for o in rows[:PAGE]],
            "has_more": len(rows) > PAGE,
        }
    )


async def _my_order(session: AsyncSession, shop: Shop, oid: str) -> Order:
    o = await orders.get_order(session, _path_id(oid, "order_not_found"))
    if not o or o.shop_id != shop.id:
        raise ApiError(404, "order_not_found")
    return o


@seller
async def order_status(request, session, user, shop):
    o = await _my_order(session, shop, request.match_info["oid"])
    new = (await _json(request)).get("status")
    allowed = orders.NEXT_STATUS.get(o.status) == new or (
        new == "cancelled"
        and o.status in orders.CANCELLABLE
        and o.status != "awaiting_payment"
    )
    if not allowed:
        raise ApiError(409, "bad_state")
    await orders.set_status(session, o, new)
    await session.commit()
    await dispatch_tg.after_status_change(request.app[BOT_KEY], session, o)
    return web.json_response({"ok": True, "order": await order_json(session, o)})


@seller
async def order_refused(request, session, user, shop):
    """The courier came back with a cash-on-delivery order: stock back, and the buyer pays first here from now on."""
    o = await _my_order(session, shop, request.match_info["oid"])
    if not await orders.mark_refused(session, o):
        raise ApiError(409, "bad_state")
    await session.commit()
    await notify_buyer_status(request.app[BOT_KEY], session, o)
    return web.json_response({"ok": True, "order": await order_json(session, o)})


@seller
async def order_allow_cod(request, session, user, shop):
    o = await _my_order(session, shop, request.match_info["oid"])
    lifted = await orders.allow_cod(session, shop.id, o.buyer_id)
    await session.commit()
    return web.json_response({"ok": True, "lifted": lifted})


async def _my_payment(
    session: AsyncSession, shop: Shop, pid: str
) -> tuple[Payment, Order]:
    p = await session.get(Payment, _path_id(pid, "payment_not_found"))
    o = await orders.get_order(session, p.order_id) if p and p.order_id else None
    if not p or not o or o.shop_id != shop.id:
        raise ApiError(404, "payment_not_found")
    return p, o


@seller
async def payment_decide(request, session, user, shop):
    p, o = await _my_payment(session, shop, request.match_info["pid"])
    body = await _json(request)
    if not isinstance(body.get("received"), bool):
        raise ApiError(400, "received")
    if p.status != "pending_seller":
        raise ApiError(409, "bad_state")
    await pay_svc.seller_decide(session, p, o, body["received"])
    await session.commit()
    await notify_buyer_payment_decision(
        request.app[BOT_KEY], session, o, body["received"]
    )
    return web.json_response({"ok": True, "order": await order_json(session, o)})


@seller
async def payment_screenshot(request, session, user, shop):
    p, _o = await _my_payment(session, shop, request.match_info["pid"])
    if not p.screenshot_file_id:
        raise ApiError(404, "no_screenshot")
    buf = io.BytesIO()
    try:
        await request.app[BOT_KEY].download(p.screenshot_file_id, destination=buf)
    except Exception:
        log.warning("screenshot download failed", exc_info=True)
        raise ApiError(502, "download_failed")
    return web.Response(
        body=buf.getvalue(),
        content_type="image/jpeg",
        headers={"Cache-Control": "private, max-age=300"},
    )


# ---------------- products ----------------
@seller
async def list_products(request, session, user, shop):
    q = select(Product).where(Product.shop_id == shop.id)
    text = request.query.get("q", "").strip()[:60]
    if text:
        q = q.where(
            Product.title.ilike(
                "%" + text.replace("%", r"\%").replace("_", r"\_") + "%", escape="\\"
            )
        )
    page = _int(request.query.get("page", "0"), "bad_page", 0, 1000)
    rows = (
        await session.scalars(
            q.order_by(Product.id.desc()).limit(PAGE + 1).offset(page * PAGE)
        )
    ).all()
    used, limit = await plans.product_quota(session, shop)
    return web.json_response(
        {
            "items": [product_json(p) for p in rows[:PAGE]],
            "has_more": len(rows) > PAGE,
            "quota": {
                "used": used,
                "limit": limit,
                "unlimited": limit >= plans.UNLIMITED,
            },
        }
    )


async def _my_product(session: AsyncSession, shop: Shop, pid: str) -> Product:
    p = await session.get(Product, _path_id(pid, "product_not_found"))
    if not p or p.shop_id != shop.id:
        raise ApiError(404, "product_not_found")
    return p


@seller
async def create_product(request, session, user, shop):
    b = await _json(request)
    ok, used, limit = await plans.can_add_product(session, shop)
    if not ok:
        raise ApiError(402, "plan_limit", used=used, limit=limit)
    if "variants" not in b:
        raise ApiError(400, "variants")
    p = Product(
        shop_id=shop.id,
        title=_text(b.get("title"), "title", 1, 150),
        description=str(b.get("description") or "").strip()[:1000],
        category_id=await _category(session, b.get("category_id")),
        options=[],
        attributes={},
        photos=[],  # empty, loaded lists: reading them below must not query the database
        variants=[],
    )
    if _sets_sale(b):
        await _require(session, shop, "promotions")
    _apply_details(p, b)
    await _apply_sale_end(session, shop, p, b)
    session.add(p)
    await session.flush()
    return web.json_response({"ok": True, "product": product_json(p)})


@seller
async def update_product(request, session, user, shop):
    p = await _my_product(session, shop, request.match_info["pid"])
    b = await _json(request)
    if "title" in b:
        p.title = _text(b["title"], "title", 1, 150)
    if "description" in b:
        p.description = str(b["description"] or "").strip()[:1000]
    if _sets_sale(b):
        await _require(session, shop, "promotions")
    _apply_details(p, b)
    await _apply_sale_end(session, shop, p, b)
    if "category_id" in b:
        p.category_id = await _category(session, b["category_id"])
    if "status" in b:
        if b["status"] not in ("active", "hidden"):
            raise ApiError(400, "status")
        p.status = b["status"]
    base.forget_photos(p)
    await session.flush()  # new variants need their ids in the answer
    return web.json_response({"ok": True, "product": product_json(p)})


def _sniff(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    return None


def _upload_allowed(user: User) -> None:
    """At most 20 pictures per seller per minute."""
    now = time.monotonic()
    window = _upload_log.setdefault(user.id, [])
    window[:] = [x for x in window if now - x < 60]
    if len(window) >= 20:
        raise ApiError(429, "too_many_requests")
    window.append(now)


async def _receive_image(request: web.Request, user: User) -> str:
    """Read one JPG/PNG from the multipart field "file", hand it to Telegram (sent to the seller's own chat, then
    deleted) and return its file_id, so pictures need no separate file hosting."""
    try:
        field = await (await request.multipart()).next()
    except Exception:
        raise ApiError(400, "file")
    if field is None or field.name != "file":
        raise ApiError(400, "file")
    data = bytearray()
    while chunk := await field.read_chunk(65536):
        data += chunk
        if len(data) > MAX_UPLOAD:
            raise ApiError(413, "too_large")
    kind = _sniff(bytes(data))
    if not kind:
        raise ApiError(415, "bad_image")
    bot = request.app[BOT_KEY]
    try:
        sent = await bot.send_photo(
            user.telegram_id, BufferedInputFile(bytes(data), filename=f"image.{kind}")
        )
        file_id = sent.photo[-1].file_id
    except Exception:
        log.warning("photo upload to Telegram failed", exc_info=True)
        raise ApiError(502, "upload_failed")
    try:
        await bot.delete_message(user.telegram_id, sent.message_id)
    except Exception:
        pass
    return file_id


@seller
async def add_photo(request, session, user, shop):
    """One product picture per request; the dashboard sends several pictures as several requests."""
    _upload_allowed(user)
    p = await _my_product(session, shop, request.match_info["pid"])
    if len(p.photos) >= photos.MAX_PHOTOS:
        raise ApiError(409, "too_many_photos", max=photos.MAX_PHOTOS)
    file_id = await _receive_image(request, user)
    try:
        photos.add(p, file_id)
    except photos.TooManyPhotos:  # another upload filled the last slot meanwhile
        raise ApiError(409, "too_many_photos", max=photos.MAX_PHOTOS)
    await session.flush()  # the new photo needs its id in the answer
    return web.json_response({"ok": True, "product": product_json(p)})


@seller
async def delete_photo(request, session, user, shop):
    p = await _my_product(session, shop, request.match_info["pid"])
    phid = _path_id(request.match_info["phid"], "photo_not_found")
    base._photo_cache.pop(phid, None)
    if not photos.remove(p, phid):
        raise ApiError(404, "photo_not_found")
    await session.flush()
    return web.json_response({"ok": True, "product": product_json(p)})


@seller
async def order_photos(request, session, user, shop):
    """Body {"ids": [...]}: every photo of the product in the new order; the first becomes the cover."""
    p = await _my_product(session, shop, request.match_info["pid"])
    ids = (await _json(request)).get("ids")
    if not (
        isinstance(ids, list)
        and all(isinstance(x, int) and not isinstance(x, bool) for x in ids)
        and photos.set_order(p, ids)
    ):
        raise ApiError(400, "photo_order")
    return web.json_response({"ok": True, "product": product_json(p)})


# ---------------- settings: shop info, delivery zones, payment accounts ----------------
async def _settings_json(
    request: web.Request, session: AsyncSession, shop: Shop
) -> dict:
    accounts = await pay_svc.list_accounts(session, shop.id)
    try:
        username = (await request.app[BOT_KEY].me()).username
    except Exception:
        username = None
    cats = await catalog.list_categories(session)
    return {
        "shop": {
            "name": shop.name,
            "slug": shop.slug,
            "description": shop.description or "",
            "city": shop.city,
            "phone": shop.phone,
            "accept_cod": shop.accept_cod,
            "verified": shop.verified,
            "logo": base.shop_image_url(shop, "logo"),
            "cover": base.shop_image_url(shop, "cover"),
            "address": shop.address,
            "hours": shop.hours,
            "policy": shop.policy,
            "links": {k: (shop.links or {}).get(k, "") for k in shop_profile.LINK_SITES},
            "free_delivery_over": float(shop.free_delivery_over) if shop.free_delivery_over is not None else None,
            "low_stock_at": shop.low_stock_at,
            "pickup": {"lat": shop.pickup_lat, "lng": shop.pickup_lng} if shop.pickup_lat is not None else None,
            "km_base_fee": float(shop.km_base_fee) if shop.km_base_fee is not None else None,
            "km_fee": float(shop.km_fee) if shop.km_fee is not None else None,
            "km_max": shop.km_max,
            "friend_reward": {"kind": shop.friend_reward_kind, "value": float(shop.friend_reward_value)}
            if shop.friend_reward_value is not None else None,
            "deals": [{"min_qty": d.min_qty, "percent": d.percent} for d in await deals.tiers(session, shop)],
        },
        "role": request.get("role", "owner"),
        "channel": await _channel_json(session, shop),
        "discount_codes": [await _code_json(session, c) for c in await discounts.list_codes(session, shop.id)],
        "bot_username": username,
        "staff": [
            {"id": u.id, "name": u.name or str(u.telegram_id), "role": role}
            for u, role in await members.list_members(session, shop.id)
        ],
        "couriers": [
            {"id": u.id, "name": u.name or str(u.telegram_id), "available": c.available}
            for u, c in await members.list_couriers(session, shop.id)
        ],
        "courier_max": members.MAX_COURIERS,
        "zones": [
            {"id": z.id, "name": z.name, "fee": float(z.fee)}
            for z in await delivery.list_zones(session, shop.id)
        ],
        "accounts": [
            {
                "id": a.id,
                "provider": a.provider,
                "label": pay_svc.account_label(a),
                "number": a.account_number,
                "holder": a.holder_name,
            }
            for a in accounts
        ],
        "providers": [
            {"key": k, "label": v.label, "wallet": v.wallet}
            for k, v in PROVIDERS.items()
        ],
        "categories": [
            {
                "id": c.id,
                "name": catalog.cat_name(c, request["lang"]),
                "attributes": catalog.attribute_template(c, request["lang"]),
            }
            for c in cats
        ],
        "share_link": catalog.shop_link(username, shop.slug) if username else None,
        "poster_url": poster.poster_url(shop),
        # the advert website switch, offered only once the website exists (SITE_URL)
        "website": {"on": shop.on_website, "url": catalog.website_shop_url(shop)} if catalog.website_enabled() else None,
    }


@seller
async def get_settings(request, session, user, shop):
    return web.json_response(await _settings_json(request, session, shop))


@owner
async def update_shop(request, session, user, shop):
    b = await _json(request)
    if "name" in b:
        shop.name = _text(b["name"], "name", 1, 100)
    if "description" in b:
        shop.description = str(b["description"] or "").strip()[:500]
    if "city" in b:
        shop.city = _text(b["city"], "city", 1, 60)
    if "phone" in b:
        phone = norm_phone(str(b["phone"]))
        if not phone:
            raise ApiError(400, "phone")
        shop.phone = phone
    if "accept_cod" in b:
        if not isinstance(b["accept_cod"], bool):
            raise ApiError(400, "accept_cod")
        if not b["accept_cod"] and not await pay_svc.list_accounts(session, shop.id):
            raise ApiError(409, "need_account")  # buyers must always have a way to pay
        shop.accept_cod = b["accept_cod"]
    if "on_website" in b:
        if not isinstance(b["on_website"], bool) or not catalog.website_enabled():
            raise ApiError(400, "on_website")
        shop.on_website = b["on_website"]
    if "address" in b:
        shop.address = " ".join(str(b["address"] or "").split())[:200]
    if "hours" in b:
        shop.hours = " ".join(str(b["hours"] or "").split())[:120]
    if "policy" in b:
        shop.policy = str(b["policy"] or "").strip()[:500]
    if "links" in b:
        try:
            shop.links = shop_profile.clean_links(b["links"])
        except shop_profile.Invalid as e:
            raise ApiError(400, e.code)
    if "pickup" in b:  # {"lat", "lng"} or null
        pin = b["pickup"]
        if pin is None:
            shop.pickup_lat = shop.pickup_lng = None
        else:
            try:
                lat, lng = float(pin["lat"]), float(pin["lng"])
            except (TypeError, ValueError, KeyError):
                raise ApiError(400, "pickup")
            if not (-90 <= lat <= 90 and -180 <= lng <= 180):
                raise ApiError(400, "pickup")
            shop.pickup_lat, shop.pickup_lng = lat, lng
    for field in ("km_base_fee", "km_fee"):  # empty = not set (no per-km fee = no distance pricing)
        if field in b:
            v = b[field]
            setattr(shop, field, None if v in (None, "") else _money(v, field, allow_zero=True, hi=Decimal("100000")))
    if "km_max" in b:
        shop.km_max = None if b["km_max"] in (None, "") else _int(b["km_max"], "km_max", 1, 1000)
    if "low_stock_at" in b:
        shop.low_stock_at = _int(b["low_stock_at"], "low_stock_at", 0, 1000)
    if "free_delivery_over" in b:  # empty = always charge the zone's fee
        v = b["free_delivery_over"]
        shop.free_delivery_over = None if v in (None, "") else _money(v, "free_delivery_over")
    if "friend_reward" in b:  # {"kind": "percent"|"fixed", "value": 10}, or null to stop offering it
        fr = b["friend_reward"]
        value = None if not isinstance(fr, dict) or fr.get("value") in (None, "") else _money(fr["value"], "friend_reward")
        try:
            await friends.set_reward(session, shop, fr.get("kind") if value is not None else None, value)
        except entitlements.NotInPlan as e:
            raise ApiError(402, "plan_promotions", plan=e.plan.name)
        except friends.Invalid:
            raise ApiError(400, "friend_reward")
    if "deals" in b:  # [{"min_qty": 3, "percent": 10}, ...], up to 3; [] switches quantity deals off
        raw = b["deals"]
        if not isinstance(raw, list) or len(raw) > deals.MAX_TIERS or not all(isinstance(r, dict) for r in raw):
            raise ApiError(400, "deals")
        rows = [(_int(r.get("min_qty"), "deals", 2, 999), _int(r.get("percent"), "deals", 1, deals.MAX_PERCENT)) for r in raw]
        try:
            await deals.set_tiers(session, shop, rows)
        except entitlements.NotInPlan as e:
            raise ApiError(402, "plan_promotions", plan=e.plan.name)
        except deals.Invalid:
            raise ApiError(400, "deals")
    return web.json_response(await _settings_json(request, session, shop))


@owner
async def set_shop_image(request, session, user, shop):
    """POST /api/seller/shop/logo|cover with a picture; DELETE removes it."""
    column = base.SHOP_IMAGES[request.match_info["kind"]]
    if request.method == "DELETE":
        setattr(shop, column, None)
    else:
        _upload_allowed(user)
        setattr(shop, column, await _receive_image(request, user))
    return web.json_response(await _settings_json(request, session, shop))


@owner
async def add_zone(request, session, user, shop):
    b = await _json(request)
    await delivery.add_zone(
        session,
        shop.id,
        _text(b.get("name"), "name", 1, 60),
        _money(b.get("fee", 0), "fee", allow_zero=True, hi=Decimal("100000")),
    )
    return web.json_response(await _settings_json(request, session, shop))


@owner
async def delete_zone(request, session, user, shop):
    z = await session.get(
        DeliveryZone, _path_id(request.match_info["zid"], "zone_not_found")
    )
    if not z or z.shop_id != shop.id:
        raise ApiError(404, "zone_not_found")
    z.active = False
    return web.json_response(await _settings_json(request, session, shop))


@owner
async def add_account(request, session, user, shop):
    b = await _json(request)
    provider = b.get("provider")
    if provider not in PROVIDERS:
        raise ApiError(400, "provider")
    raw = str(b.get("number", ""))
    if PROVIDERS[provider].wallet:
        phone = norm_phone(raw)
        number = phone.lstrip("+") if phone else None
    else:
        digits = "".join(ch for ch in raw if ch.isdigit())
        number = digits if 6 <= len(digits) <= 20 else None
    if not number:
        raise ApiError(400, "number")
    label = _text(b.get("label"), "label", 1, 60) if provider == "other" else ""
    session.add(
        ShopPaymentAccount(
            shop_id=shop.id,
            provider=provider,
            label=label,
            account_number=number,
            holder_name=_text(b.get("holder"), "holder", 1, 100),
        )
    )
    await session.flush()
    return web.json_response(await _settings_json(request, session, shop))


@owner
async def delete_account(request, session, user, shop):
    a = await session.get(
        ShopPaymentAccount, _path_id(request.match_info["aid"], "account_not_found")
    )
    if not a or a.shop_id != shop.id or not a.active:
        raise ApiError(404, "account_not_found")
    if not shop.accept_cod and len(await pay_svc.list_accounts(session, shop.id)) <= 1:
        raise ApiError(409, "need_account")
    a.active = False  # soft delete: existing orders still point at it
    return web.json_response(await _settings_json(request, session, shop))


# ---------------- courier link ----------------
@seller
async def courier_link(request, session, user, shop):
    o = await session.get(Order, _path_id(request.match_info["oid"], "order_not_found"))
    if not o or o.shop_id != shop.id:
        raise ApiError(404, "order_not_found")
    if o.status not in courier.OPEN_STATUSES or not settings.public_url:
        raise ApiError(409, "bad_state")
    return web.json_response({"url": f"{settings.public_url}/c/{courier.link_for(o)}", "days": courier.COURIER_VALID.days})


# ---------------- order export ----------------
@seller
async def export_orders(request, session, user, shop):
    await _require(session, shop, "insights")
    """The file goes to the user's chat: some Telegram apps can't download files from inside a Mini App."""
    n = await insights.send_export(request.app[BOT_KEY], session, shop, user.telegram_id, request["lang"])
    return web.json_response({"ok": True, "lines": n})


# ---------------- messages to past buyers (owner) ----------------
async def _broadcast_info(session: AsyncSession, shop: Shop) -> dict:
    used, limit = await broadcasts.quota(session, shop)
    products = (await session.scalars(
        select(Product).where(Product.shop_id == shop.id, Product.status == "active").order_by(Product.id.desc()).limit(50)
    )).all()
    return {
        "recipients": await broadcasts.count_recipients(session, shop.id),
        "used": used, "limit": limit, "max_length": broadcasts.TEXT_MAX,
        "products": [{"id": p.id, "title": p.title} for p in products],
        "recent": [{"text": b.text, "status": b.status, "sent": b.sent, "failed": b.failed,
                    "created_at": b.created_at.isoformat() + "Z"} for b in await broadcasts.recent(session, shop.id)],
    }


@owner
async def broadcast_info(request, session, user, shop):
    return web.json_response(await _broadcast_info(session, shop))


@owner
async def broadcast_send(request, session, user, shop):
    b = await _json(request)
    pid = b.get("product_id")
    try:
        await broadcasts.create(session, shop, user, str(b.get("text") or ""),
                                _int(pid, "bc_product") if pid not in (None, "") else None)
    except entitlements.NotInPlan as e:
        raise ApiError(402, "plan_broadcasts", plan=e.plan.name)
    except broadcasts.Invalid as e:
        raise ApiError(400, "bc_" + e.code)
    await session.commit()
    return web.json_response(await _broadcast_info(session, shop))


# ---------------- discount codes (owner) ----------------
async def _code_json(session: AsyncSession, c) -> dict:
    out = {
        "id": c.id, "code": c.code, "kind": c.kind, "value": float(c.value), "min_subtotal": float(c.min_subtotal),
        "max_uses": c.max_uses, "used": c.used, "active": c.active,
        "expires_at": c.expires_at.isoformat() + "Z" if c.expires_at else None,
        "partner": c.partner or None,
    }
    if c.partner:  # a creator's code: their numbers, and the page that shows them the same numbers
        st = await discounts.partner_stats(session, c)
        out.update(commission_percent=float(c.commission_percent) if c.commission_percent else None,
                   stats={"orders": st.orders, "pending": st.pending, "sales": float(st.sales),
                          "earned": float(st.earned), "paid": float(st.paid), "owed": float(st.owed)},
                   partner_url=f"{settings.public_url}/k/{c.partner_token}" if settings.public_url else None)
    return out


@owner
async def add_code(request, session, user, shop):
    await _require(session, shop, "promotions")
    b = await _json(request)
    try:
        await discounts.create(
            session, shop, str(b.get("code") or ""), b.get("kind"), _money(b.get("value"), "value"),
            _money(b.get("min_subtotal") or 0, "min", allow_zero=True),
            None if b.get("max_uses") in (None, "") else _int(b["max_uses"], "uses", 1, 100000),
            None if b.get("days") in (None, "") else _int(b["days"], "days", 1, 365),
            str(b.get("partner") or ""),
            None if b.get("commission") in (None, "") else _money(b["commission"], "code_commission"),
        )
    except discounts.Invalid as e:
        raise ApiError(400, "code_" + e.code)
    return web.json_response(await _settings_json(request, session, shop))


@owner
async def code_paid(request, session, user, shop):
    """The shop paid the creator what they earned so far."""
    c = await session.get(DiscountCode, _path_id(request.match_info["cid"], "code_not_found"))
    if not c or c.shop_id != shop.id or not c.partner:
        raise ApiError(404, "code_not_found")
    await discounts.record_payment(session, c)
    return web.json_response(await _settings_json(request, session, shop))


@owner
async def toggle_code(request, session, user, shop):
    c = await session.get(DiscountCode, _path_id(request.match_info["cid"], "code_not_found"))
    if not c or c.shop_id != shop.id:
        raise ApiError(404, "code_not_found")
    c.active = not c.active
    return web.json_response(await _settings_json(request, session, shop))


# ---------------- channel ----------------
async def _channel_json(session: AsyncSession, shop: Shop) -> dict | None:
    ch = await channels.get_channel(session, shop.id)
    return {"title": ch.title, "username": ch.username} if ch else None


@seller
async def post_to_channel(request, session, user, shop):
    p = await _my_product(session, shop, request.match_info["pid"])
    if p.status != "active":
        raise ApiError(409, "hidden_product")
    try:
        post, ch = await channels.post_product(request.app[BOT_KEY], session, p)
    except channels.NoChannel:
        raise ApiError(409, "no_channel")
    except channels.PostFailed:
        raise ApiError(502, "post_failed")
    except entitlements.NotInPlan as e:
        raise ApiError(402, "plan_posts", plan=e.plan.name, limit=e.limit)
    return web.json_response({"ok": True, "url": channels.post_url(ch, post.message_id)})


@owner
async def unlink_channel(request, session, user, shop):
    ch = await channels.get_channel(session, shop.id)
    if ch:
        await channels.unlink(session, ch.chat_id)
        try:
            await request.app[BOT_KEY].leave_chat(ch.chat_id)  # so it doesn't link itself again
        except Exception:
            log.info("could not leave channel %s", ch.chat_id, exc_info=True)
    return web.json_response(await _settings_json(request, session, shop))


# ---------------- staff (owner only) ----------------
@owner
async def staff_invite(request, session, user, shop):
    try:
        token = await members.create_invite(session, shop, "staff")
    except entitlements.NotInPlan as e:
        raise ApiError(402, "plan_staff", plan=e.plan.name, limit=e.limit)
    username = (await request.app[BOT_KEY].me()).username
    return web.json_response({"link": f"https://t.me/{username}?start=staff_{token}",
                              "hours": int(members.INVITE_VALID.total_seconds() // 3600)})


@owner
async def staff_remove(request, session, user, shop):
    uid = _path_id(request.match_info["uid"], "member_not_found")
    if not await members.remove_staff(session, shop.id, uid):
        raise ApiError(404, "member_not_found")
    return web.json_response(await _settings_json(request, session, shop))


# ---------------- couriers (list: owner only; asking for one: owner and staff) ----------------
@owner
async def courier_invite(request, session, user, shop):
    try:
        token = await members.create_invite(session, shop, "courier")
    except members.CourierListFull:
        raise ApiError(409, "courier_full", limit=members.MAX_COURIERS)
    username = (await request.app[BOT_KEY].me()).username
    return web.json_response({"link": f"https://t.me/{username}?start=courier_{token}",
                              "hours": int(members.INVITE_VALID.total_seconds() // 3600)})


@owner
async def courier_remove(request, session, user, shop):
    uid = _path_id(request.match_info["uid"], "courier_not_found")
    if not await dispatch_tg.remove_courier(request.app[BOT_KEY], session, shop, uid):
        raise ApiError(404, "courier_not_found")
    return web.json_response(await _settings_json(request, session, shop))


@seller
async def find_courier(request, session, user, shop):
    o = await _my_order(session, shop, request.match_info["oid"])
    try:
        n = await dispatch_tg.find_courier(request.app[BOT_KEY], session, o)
    except dispatch_tg.NoCourier as e:
        raise ApiError(409, "courier_" + e.reason)
    await session.commit()
    return web.json_response({"offered": n, "order": await order_json(session, o)})


def register(app: web.Application) -> None:
    r = app.router
    r.add_get("/app/seller.js", seller_script)
    r.add_get("/api/seller/overview", overview)
    r.add_get("/api/seller/orders", list_orders)
    r.add_post("/api/seller/orders/{oid}/status", order_status)
    r.add_post("/api/seller/orders/{oid}/refused", order_refused)
    r.add_post("/api/seller/orders/{oid}/allow-cod", order_allow_cod)
    r.add_post("/api/seller/payments/{pid}/decide", payment_decide)
    r.add_get("/api/seller/payments/{pid}/screenshot", payment_screenshot)
    r.add_get("/api/seller/products", list_products)
    r.add_post("/api/seller/products", create_product)
    r.add_patch("/api/seller/products/{pid}", update_product)
    r.add_post("/api/seller/products/{pid}/photos", add_photo)
    r.add_delete("/api/seller/products/{pid}/photos/{phid}", delete_photo)
    r.add_post("/api/seller/products/{pid}/photos/order", order_photos)
    r.add_get("/api/seller/settings", get_settings)
    r.add_patch("/api/seller/shop", update_shop)
    r.add_post("/api/seller/shop/{kind:logo|cover}", set_shop_image)
    r.add_delete("/api/seller/shop/{kind:logo|cover}", set_shop_image)
    r.add_post("/api/seller/zones", add_zone)
    r.add_delete("/api/seller/zones/{zid}", delete_zone)
    r.add_post("/api/seller/accounts", add_account)
    r.add_delete("/api/seller/accounts/{aid}", delete_account)
    r.add_post("/api/seller/staff/invite", staff_invite)
    r.add_post("/api/seller/products/{pid}/post", post_to_channel)
    r.add_post("/api/seller/codes", add_code)
    r.add_post("/api/seller/export", export_orders)
    r.add_get("/api/seller/broadcasts", broadcast_info)
    r.add_post("/api/seller/broadcasts", broadcast_send)
    r.add_post("/api/seller/orders/{oid}/courier", courier_link)
    r.add_post("/api/seller/codes/{cid}/toggle", toggle_code)
    r.add_post("/api/seller/codes/{cid}/paid", code_paid)
    r.add_delete("/api/seller/channel", unlink_channel)
    r.add_delete("/api/seller/staff/{uid}", staff_remove)
    r.add_post("/api/seller/couriers/invite", courier_invite)
    r.add_delete("/api/seller/couriers/{uid}", courier_remove)
    r.add_post("/api/seller/orders/{oid}/find-courier", find_courier)


async def seller_script(request: web.Request) -> web.StreamResponse:
    return web.FileResponse(
        base.STATIC / "seller.js", headers={"Cache-Control": "no-cache"}
    )
