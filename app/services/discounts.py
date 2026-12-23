"""Discount codes and free delivery.

A code takes a percent or a fixed amount off the items (never the delivery fee). Its use is counted when the order
is placed, with the code's row locked so its last allowed use can't be taken twice; a cancelled order gives the use
back. Free delivery applies when the items, after the discount, reach the shop's threshold."""

import re
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import DiscountCode, Shop
from app.services.entitlements import effective_plan, require

CODE_RE = re.compile(r"^[A-Z0-9_-]{3,20}$")
CENT = Decimal("0.01")


class Invalid(ValueError):
    """A seller's code settings are wrong. code: code | kind | value | min | uses | days | taken"""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class BadCode(ValueError):
    """A buyer's code can't be used. reason: unknown | expired | used_up | min ; `minimum` is set for "min"."""

    def __init__(self, reason: str, minimum: Decimal | None = None):
        super().__init__(reason)
        self.reason, self.minimum = reason, minimum


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def normalize(code: str) -> str:
    return (code or "").strip().upper()


async def create(session: AsyncSession, shop: Shop, code: str, kind: str, value: Decimal,
                 min_subtotal: Decimal = Decimal(0), max_uses: int | None = None, days: int | None = None) -> DiscountCode:
    await require(session, shop, "promotions")  # NotInPlan on plans without discount codes
    code = normalize(code)
    if not CODE_RE.match(code):
        raise Invalid("code")
    if kind not in ("percent", "fixed"):
        raise Invalid("kind")
    if value <= 0 or (kind == "percent" and value > 90):  # 90% at most: a typo can't make everything free
        raise Invalid("value")
    if min_subtotal < 0:
        raise Invalid("min")
    if max_uses is not None and max_uses < 1:
        raise Invalid("uses")
    if days is not None and not 1 <= days <= 365:
        raise Invalid("days")
    if await session.scalar(select(DiscountCode.id).where(DiscountCode.shop_id == shop.id, DiscountCode.code == code)):
        raise Invalid("taken")
    dc = DiscountCode(shop_id=shop.id, code=code, kind=kind, value=value.quantize(CENT),
                      min_subtotal=min_subtotal.quantize(CENT), max_uses=max_uses,
                      expires_at=utcnow() + timedelta(days=days) if days else None)
    session.add(dc)
    await session.flush()
    return dc


async def list_codes(session: AsyncSession, shop_id: int) -> list[DiscountCode]:
    """The seller's own codes. Personal codes (invite a friend) are made by the bot and left out."""
    return list((await session.scalars(
        select(DiscountCode).where(DiscountCode.shop_id == shop_id, DiscountCode.user_id.is_(None))
        .order_by(DiscountCode.active.desc(), DiscountCode.id.desc())
    )).all())


def amount(dc: DiscountCode, subtotal: Decimal) -> Decimal:
    off = subtotal * dc.value / 100 if dc.kind == "percent" else dc.value
    return min(off, subtotal).quantize(CENT, rounding=ROUND_HALF_UP)


async def quote(session: AsyncSession, shop_id: int, code: str, subtotal: Decimal, user_id: int,
                lock: bool = False) -> tuple[DiscountCode, Decimal]:
    """(code row, amount off) if this buyer can use the code on an order of this subtotal; BadCode otherwise.
    With lock (when placing the order) the row stays locked until commit."""
    q = select(DiscountCode).where(DiscountCode.shop_id == shop_id, DiscountCode.code == normalize(code))
    dc = await session.scalar(q.with_for_update() if lock else q)
    if dc is None or not dc.active or (dc.user_id is not None and dc.user_id != user_id):
        raise BadCode("unknown")  # someone else's personal code looks like no code at all
    if not (await effective_plan(session, await session.get(Shop, shop_id))).promotions:
        raise BadCode("unknown")  # the shop's plan no longer includes discount codes
    if dc.expires_at is not None and dc.expires_at < utcnow():
        raise BadCode("expired")
    if dc.max_uses is not None and dc.used >= dc.max_uses:
        raise BadCode("used_up")
    if subtotal < dc.min_subtotal:
        raise BadCode("min", dc.min_subtotal)
    return dc, amount(dc, subtotal)


async def release(session: AsyncSession, shop_id: int, code: str) -> None:
    """A cancelled order gives its use back."""
    dc = await session.scalar(
        select(DiscountCode).where(DiscountCode.shop_id == shop_id, DiscountCode.code == code).with_for_update()
    )
    if dc and dc.used > 0:
        dc.used -= 1


def delivery_fee(shop: Shop, zone_fee: Decimal, items_after_discount: Decimal) -> Decimal:
    if shop.free_delivery_over is not None and items_after_discount >= shop.free_delivery_over:
        return Decimal(0)
    return Decimal(zone_fee)
