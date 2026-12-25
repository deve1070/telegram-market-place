"""Offers to a shop's couriers: when an order is packed (or the seller asks earlier), every available courier on the
shop's list gets an offer; the first to accept is assigned (orders.courier_id, set under a row lock) and delivers
from their own chat. Before accepting, a courier sees only the area and the money (see offer_facts); the buyer's
name, phone, address and pin go only to the assigned courier. The Telegram side is app/bot/dispatch.py."""

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CourierOffer, Order, Shop, ShopCourier, User
from app.services import distance, members, orders

OFFERABLE = ("accepted", "packed")  # an order couriers can be offered and can accept: ready or nearly ready
RELEASABLE = OFFERABLE  # the assigned courier can hand it back until they picked it up
NO_TAKER_AFTER = timedelta(minutes=5)  # then the shop is told nobody accepted


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class NotAccepted(ValueError):
    """reason: taken (another courier was first) | gone (cancelled, moved on, or the courier was removed)"""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass
class OfferFacts:
    """What every courier sees before accepting: no buyer name, phone, address text or pin."""

    pickup: str  # the shop's address, else its city
    area: str  # the delivery zone's name, else "" (then km may say how far)
    km: int | None  # straight-line distance from the shop's pickup pin to the buyer's pin, when both are known
    items: int  # pieces in the parcel
    fee: Decimal  # the delivery fee the buyer pays
    collect: Decimal | None  # cash to collect at the door; None when already paid


async def available_couriers(session: AsyncSession, shop_id: int) -> list[User]:
    rows = await session.scalars(
        select(User).join(ShopCourier, ShopCourier.user_id == User.id)
        .where(ShopCourier.shop_id == shop_id, ShopCourier.available.is_(True)).order_by(ShopCourier.id))
    return list(rows)


def can_offer(order: Order) -> bool:
    return order.status in OFFERABLE and order.courier_id is None


def should_auto_offer(order: Order) -> bool:
    """The order has just become packed and nobody has it or is being asked: offer it on its own."""
    return order.status == "packed" and order.courier_id is None and order.courier_offered_at is None


async def offer_facts(session: AsyncSession, order: Order) -> OfferFacts:
    shop = await session.get(Shop, order.shop_id)
    km = None
    if order.lat is not None and shop.pickup_lat is not None:
        km = round(distance.km_between(shop.pickup_lat, shop.pickup_lng, order.lat, order.lng))
    items = sum(i.qty for i in await orders.get_items(session, order.id))
    unpaid_cod = order.payment_method == "cod" and order.payment_status != "paid"
    return OfferFacts(pickup=shop.address or shop.city, area=order.delivery_zone or "", km=km, items=items,
                      fee=order.delivery_fee, collect=order.total if unpaid_cod else None)


async def take_offers(session: AsyncSession, order_id: int) -> list[CourierOffer]:
    """The order's offer messages, removed from the table: the caller edits them (taken, cancelled, sent again)."""
    rows = list(await session.scalars(select(CourierOffer).where(CourierOffer.order_id == order_id)))
    await session.execute(delete(CourierOffer).where(CourierOffer.order_id == order_id))
    return rows


async def record_offer(session: AsyncSession, order: Order, user: User, chat_id: int, message_id: int) -> None:
    await session.execute(
        pg_insert(CourierOffer).values(order_id=order.id, user_id=user.id, chat_id=chat_id, message_id=message_id)
        .on_conflict_do_update(index_elements=["order_id", "user_id"],
                               set_={"chat_id": chat_id, "message_id": message_id}))


def mark_offered(order: Order) -> None:
    order.courier_offered_at = utcnow()


async def accept(session: AsyncSession, order_id: int, user: User) -> Order:
    """Assigns the order to this courier if nobody was first. The order row is locked while deciding, so two
    couriers tapping at once can't both get it."""
    o = await session.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if o is None or o.status not in OFFERABLE or not await members.courier_of(session, o.shop_id, user.id):
        raise NotAccepted("gone")
    if o.courier_id is not None:
        raise NotAccepted("taken" if o.courier_id != user.id else "gone")
    o.courier_id = user.id
    o.courier_offered_at = None
    return o


async def assigned_order(session: AsyncSession, order_id: int, user: User) -> Order | None:
    """The order if this user is its assigned courier and it is still open (accepted, packed or shipped)."""
    o = await session.get(Order, order_id)
    if o is None or o.courier_id != user.id or o.status not in ("accepted", "packed", "shipped"):
        return None
    return o


def release(order: Order) -> bool:
    """The assigned courier hands the order back before picking it up. False once picked up."""
    if order.status not in RELEASABLE:
        return False
    order.courier_id = None
    return True


async def picked_up(session: AsyncSession, order: Order) -> bool:
    """The assigned courier has the parcel: the order is out for delivery. False if it already was."""
    if order.status not in OFFERABLE:
        return False
    await orders.set_status(session, order, "shipped")
    return True


async def no_taker_due(session: AsyncSession) -> list[Order]:
    """Orders offered more than NO_TAKER_AFTER ago that nobody accepted. Their offer time is cleared, so the shop is
    told once; sending the offer again starts a new wait."""
    rows = list(await session.scalars(
        select(Order).where(Order.courier_offered_at < utcnow() - NO_TAKER_AFTER, Order.courier_id.is_(None),
                            Order.status.in_(OFFERABLE)).with_for_update(skip_locked=True)))
    for o in rows:
        o.courier_offered_at = None
    return rows
