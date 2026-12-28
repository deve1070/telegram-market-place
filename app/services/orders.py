import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import (
    CodBlock,
    DeliveryZone,
    Order,
    OrderItem,
    ProductVariant,
    Shop,
    ShopPaymentAccount,
    User,
)
from app.services import cart, deals, discounts, distance, friends

# Seller-driven transitions (docs/dev_plans/delivery_confirmation.md). "handed_over": the seller or courier says the
# buyer has it, and the buyer is asked to confirm; "problem": the buyer says they did not receive it, and the seller
# reports the delivery again (back to handed_over) or cancels. Only confirm() reaches "delivered".
NEXT_STATUS = {"placed": "accepted", "accepted": "packed", "packed": "shipped", "shipped": "handed_over",
               "problem": "handed_over"}
CANCELLABLE = {"awaiting_payment", "placed", "accepted", "problem"}
SALE_STATUSES = ("placed", "accepted", "packed", "shipped", "handed_over", "problem", "delivered")  # count as sales
CONFIRMABLE = ("shipped", "handed_over", "problem")  # the buyer can say "I received it"
REMIND_AFTER = timedelta(days=1)  # a handed-over order the buyer has not confirmed: one reminder
AUTO_CONFIRM_AFTER = timedelta(days=3)  # then it is confirmed for the buyer
ESCALATE_AFTER = timedelta(days=2)  # a "not received" problem the seller has not resolved goes to the admin
# a cash-on-delivery order the buyer can refuse at the door: it may already be with a courier
REFUSABLE = {"accepted", "packed", "shipped"}


class OutOfStock(ValueError):
    pass


class BadPaymentMethod(ValueError):
    pass


class CodNotAllowed(ValueError):
    """The buyer refused a cash-on-delivery order from this shop before: they must pay first here."""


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
    subtotal, count = Decimal(0), 0
    for ci, v, p in rows:
        if p.status != "active" or not v.active or v.stock < ci.qty:
            raise OutOfStock(f"{p.title} ({v.label})" if v.label else p.title)
        subtotal += v.price * ci.qty
        count += ci.qty
    shop_id = rows[0][2].shop_id
    shop = await session.get(Shop, shop_id)
    if (
        shop is None or shop.status != "active"
    ):  # suspended / removed shops can't take new orders
        raise ShopUnavailable()
    if account is not None and (account.shop_id != shop_id or not account.active):
        raise BadPaymentMethod()
    if account is None:  # cash on delivery
        if not shop.accept_cod:
            raise BadPaymentMethod()
        if await cod_blocked(session, shop_id, user.id):
            raise CodNotAllowed()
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
    try:
        price = await deals.items_price(session, shop, subtotal, count, discount_code, user.id, lock=True)
    except discounts.BadCode as e:
        raise BadDiscount(e.reason, e.minimum)
    if price.code is not None:
        price.code.used += 1
    fee = discounts.delivery_fee(shop, base_fee, price.after)
    order = Order(
        code=await _new_code(session),
        buyer_id=user.id,
        shop_id=shop_id,
        phone=phone,
        address_text=address,
        lat=lat,
        lng=lng,
        subtotal=subtotal,
        deal_discount=price.deal_off,
        deal_percent=price.deal.percent if price.deal else None,
        discount=price.code_off,
        discount_code=price.code.code if price.code else None,
        delivery_fee=fee,
        total=price.after + fee,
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


async def _give_back(session: AsyncSession, order: Order) -> None:
    """The order won't happen: its stock goes back and its discount code's use is returned."""
    for it in await get_items(session, order.id):
        v = await session.get(ProductVariant, it.variant_id)
        v.stock += it.qty  # variants are never deleted, so the one the stock came from still exists
    if order.discount_code:
        await discounts.release(session, order.shop_id, order.discount_code)


async def set_status(session: AsyncSession, order: Order, status: str) -> None:
    if status == "cancelled" and order.status in CANCELLABLE:
        await _give_back(session, order)
    if status == "handed_over":  # the buyer's 3 days to confirm or object start now
        order.handed_at, order.reminded_at = utcnow(), None
        order.problem_at = order.escalated_at = None
        order.courier_token, order.courier_expires_at = None, None  # a courier link stops working
    order.status = status


async def report_problem(session: AsyncSession, order: Order) -> bool:
    """The buyer says a handed-over order did not arrive. False if the order is not waiting for their answer."""
    if order.status != "handed_over":
        return False
    order.status, order.problem_at = "problem", utcnow()
    return True


async def confirm(session: AsyncSession, order: Order, by: str) -> None:
    """The delivery is settled: by the buyer ("I received it"), automatically after AUTO_CONFIRM_AFTER, or by the
    admin. Cash on delivery counts as paid; a friend's first delivered order earns the inviter a code."""
    assert by in ("buyer", "auto", "admin"), by
    order.status, order.confirmed_by = "delivered", by
    order.courier_token, order.courier_expires_at = None, None
    if order.payment_method == "cod":
        order.payment_status = "paid"
    await friends.on_delivered(session, order)  # a friend's first delivered order earns the inviter a code


def can_refuse(order: Order) -> bool:
    return order.payment_method == "cod" and order.payment_status != "paid" and order.status in REFUSABLE


async def mark_refused(session: AsyncSession, order: Order) -> bool:
    """The buyer refused a cash-on-delivery order at the door. The goods come back with the courier, so the stock
    goes back, and the buyer must pay first in this shop until the shop allows cash on delivery again.
    False if the order can't be refused (not cash on delivery, already paid, or not out for delivery)."""
    if not can_refuse(order):
        return False
    await _give_back(session, order)
    order.status = "refused"
    await session.execute(
        pg_insert(CodBlock)
        .values(shop_id=order.shop_id, buyer_id=order.buyer_id, order_id=order.id, created_at=utcnow())
        .on_conflict_do_nothing(index_elements=["shop_id", "buyer_id"])
    )
    return True


async def cod_blocked(session: AsyncSession, shop_id: int, buyer_id: int) -> bool:
    return bool(await session.scalar(
        select(CodBlock.id).where(CodBlock.shop_id == shop_id, CodBlock.buyer_id == buyer_id)))


async def allow_cod(session: AsyncSession, shop_id: int, buyer_id: int) -> bool:
    """The shop lifts a buyer's block. False if there was none."""
    res = await session.execute(delete(CodBlock).where(CodBlock.shop_id == shop_id, CodBlock.buyer_id == buyer_id))
    return res.rowcount > 0


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)
