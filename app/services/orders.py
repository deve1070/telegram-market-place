import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import (
    DeliveryZone,
    Order,
    OrderItem,
    ProductVariant,
    Shop,
    ShopPaymentAccount,
    User,
)
from app.services import cart, discounts, distance

# seller-driven transitions; buyer confirms "delivered"
NEXT_STATUS = {"placed": "accepted", "accepted": "packed", "packed": "shipped"}
CANCELLABLE = {"awaiting_payment", "placed", "accepted"}


class OutOfStock(ValueError):
    pass


class BadPaymentMethod(ValueError):
    pass


class BadDeliveryZone(ValueError):
    pass


class ShopUnavailable(ValueError):
    pass


class TooFar(ValueError):
    """The buyer's pin is beyond the shop's maximum delivery distance."""

    def __init__(self, km: int, max_km: int):
        super().__init__(f"{km}>{max_km}")
        self.km, self.max_km = km, max_km


class BadDiscount(ValueError):
    """The discount code can't be used (see discounts.BadCode for the reasons)."""

    def __init__(self, reason: str, minimum=None):
        super().__init__(reason)
        self.reason, self.minimum = reason, minimum


async def _new_code(session: AsyncSession) -> str:
    while True:
        code = f"M-{secrets.randbelow(900000) + 100000}"
        if not await session.scalar(select(Order.id).where(Order.code == code)):
            return code


async def place_order(
    session: AsyncSession,
    user: User,
    phone: str,
    address: str,
    lat: float | None,
    lng: float | None,
    account: ShopPaymentAccount | None = None,
    zone: DeliveryZone | None = None,
    discount_code: str | None = None,
) -> Order | None:
    rows = await cart.get_items(session, user.id)
    if not rows:
        return None
    # lock the variants' rows until commit: two buyers checking out the last unit at once can't both get it
    await session.execute(
        select(ProductVariant)
        .where(ProductVariant.id.in_([v.id for _c, v, _p in rows]))
        .with_for_update(of=ProductVariant)
        .execution_options(populate_existing=True)
    )
    subtotal = Decimal(0)
    for ci, v, p in rows:
        if p.status != "active" or not v.active or v.stock < ci.qty:
            raise OutOfStock(f"{p.title} ({v.label})" if v.label else p.title)
        subtotal += v.price * ci.qty
    shop_id = rows[0][2].shop_id
    shop = await session.get(Shop, shop_id)
    if (
        shop is None or shop.status != "active"
    ):  # suspended / removed shops can't take new orders
        raise ShopUnavailable()
    if account is not None and (account.shop_id != shop_id or not account.active):
        raise BadPaymentMethod()
    try:  # a buyer pin and a shop with distance pricing: the fee comes from the distance, no zone needed
        by_distance = distance.quote(shop, lat, lng)
    except distance.TooFar as e:
        raise TooFar(e.km, e.max_km)
    if by_distance is None:
        zones_exist = await session.scalar(
            select(func.count())
            .select_from(DeliveryZone)
            .where(DeliveryZone.shop_id == shop_id, DeliveryZone.active.is_(True))
        )
        if (zones_exist and zone is None) or (
            zone is not None and (zone.shop_id != shop_id or not zone.active)
        ):
            raise BadDeliveryZone()
        base_fee = zone.fee if zone is not None else Decimal(0)
        delivery_label = zone.name if zone is not None else None
    else:
        km, base_fee = by_distance
        delivery_label = f"{km} km"
    discount, code = Decimal(0), None
    if discount_code:
        try:
            dc, discount = await discounts.quote(session, shop_id, discount_code, subtotal, lock=True)
        except discounts.BadCode as e:
            raise BadDiscount(e.reason, e.minimum)
        dc.used += 1
        code = dc.code
    fee = discounts.delivery_fee(shop, base_fee, subtotal - discount)
    order = Order(
        code=await _new_code(session),
        buyer_id=user.id,
        shop_id=shop_id,
        phone=phone,
        address_text=address,
        lat=lat,
        lng=lng,
        subtotal=subtotal,
        discount=discount,
        discount_code=code,
        delivery_fee=fee,
        total=subtotal - discount + fee,
        delivery_zone=delivery_label,  # snapshot: the zone's name, or "4 km"
    )
    if account is None:  # cash on delivery
        order.payment_method, order.payment_status, order.status = (
            "cod",
            "unpaid",
            "placed",
        )
    else:  # pay-then-verify; stock is reserved until the payment window ends
        order.payment_method, order.payment_account_id = account.provider, account.id
        order.payment_status, order.status = "awaiting", "awaiting_payment"
        order.created_at = datetime.now(timezone.utc).replace(tzinfo=None)
        order.payment_deadline = order.created_at + timedelta(
            minutes=settings.payment_window_minutes
        )
    session.add(order)
    await session.flush()
    for ci, v, p in rows:
        v.stock -= ci.qty
        session.add(
            OrderItem(
                order_id=order.id,
                product_id=p.id,
                variant_id=v.id,
                title=p.title,
                variant_label=v.label,
                price=v.price,
                qty=ci.qty,
            )
        )
    await cart.clear(session, user.id)
    await session.flush()
    return order


async def get_order(session: AsyncSession, order_id: int):
    return await session.get(Order, order_id)


async def get_items(session: AsyncSession, order_id: int):
    return (
        await session.scalars(select(OrderItem).where(OrderItem.order_id == order_id))
    ).all()


async def list_buyer_orders(session: AsyncSession, user_id: int, limit: int = 10):
    return (
        await session.scalars(
            select(Order)
            .where(Order.buyer_id == user_id)
            .order_by(Order.id.desc())
            .limit(limit)
        )
    ).all()


async def list_shop_orders(session: AsyncSession, shop_id: int, limit: int = 15):
    return (
        await session.scalars(
            select(Order)
            .where(
                Order.shop_id == shop_id,
                Order.status.notin_(["delivered", "cancelled", "awaiting_payment"]),
            )
            .order_by(Order.id.desc())
            .limit(limit)
        )
    ).all()


async def set_status(session: AsyncSession, order: Order, status: str) -> None:
    if status == "cancelled" and order.status in CANCELLABLE:
        for it in await get_items(session, order.id):  # restock
            v = await session.get(ProductVariant, it.variant_id)
            v.stock += it.qty  # variants are never deleted, so the one the stock came from still exists
        if order.discount_code:
            await discounts.release(session, order.shop_id, order.discount_code)
    order.status = status
