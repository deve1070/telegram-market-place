"""Courier links: /c/<token> shows a courier one order (items, address, map, phone, amount to collect) without any
login, and lets them report it delivered (the buyer then confirms, see orders.confirm). Anyone holding the link sees that one order, so the token is long and
random, valid COURIER_VALID, and stops working once the order is delivered or cancelled."""

import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Order
from app.services import orders

COURIER_VALID = timedelta(days=7)
OPEN_STATUSES = ("accepted", "packed", "shipped")  # an order a courier can still deliver


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def link_for(order: Order) -> str:
    """The order's courier token, made (or renewed) now. The caller builds the URL."""
    if not order.courier_token or (order.courier_expires_at and order.courier_expires_at < utcnow()):
        order.courier_token = secrets.token_urlsafe(18)  # 24 characters
    order.courier_expires_at = utcnow() + COURIER_VALID
    return order.courier_token


async def order_for(session: AsyncSession, token: str) -> Order | None:
    """The order behind a courier link, while the link is valid and the order still open."""
    if not token or len(token) > 32:
        return None
    o = await session.scalar(select(Order).where(Order.courier_token == token))
    if o is None or o.status not in OPEN_STATUSES or (o.courier_expires_at and o.courier_expires_at < utcnow()):
        return None
    return o


async def hand_over(session: AsyncSession, o: Order) -> None:
    """The courier says the buyer has it: the buyer is asked to confirm (orders.set_status also ends the link)."""
    await orders.set_status(session, o, "handed_over")


async def mark_refused(session: AsyncSession, o: Order) -> bool:
    if not await orders.mark_refused(session, o):
        return False
    o.courier_token, o.courier_expires_at = None, None
    return True
