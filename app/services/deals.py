"""Quantity deals ("buy 3 or more, get 10% off") and the price of a cart's items.

`items_price` is the one place where an order's item discounts are worked out: the quantity deal first, then a
discount code on what remains. Placing an order, the chat's order summary and the app's checkout preview all call
it, so the amounts they show are the amounts charged."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import DiscountCode, QuantityDeal, Shop
from app.services import discounts
from app.services.entitlements import effective_plan, require

MAX_TIERS = 3
MAX_PERCENT = 50
CENT = Decimal("0.01")


class Invalid(ValueError):
    """Tiers must have 2 to 999 items and 1 to 50 percent, with more items always giving more off."""


async def tiers(session: AsyncSession, shop: Shop) -> list[QuantityDeal]:
    """The shop's tiers by item count; none when its plan doesn't include promotions."""
    if not (await effective_plan(session, shop)).promotions:
        return []
    return list((await session.scalars(
        select(QuantityDeal).where(QuantityDeal.shop_id == shop.id).order_by(QuantityDeal.min_qty))).all())


async def set_tiers(session: AsyncSession, shop: Shop, rows: list[tuple[int, int]]) -> None:
    """Replace the shop's tiers with [(min_qty, percent)]. An empty list switches deals off."""
    rows = sorted(rows)
    if rows:
        await require(session, shop, "promotions")
    if len(rows) > MAX_TIERS or any(not (2 <= q <= 999 and 1 <= p <= MAX_PERCENT) for q, p in rows):
        raise Invalid()
    for (q1, p1), (q2, p2) in zip(rows, rows[1:]):
        if q1 == q2 or p1 >= p2:
            raise Invalid()
    await session.execute(delete(QuantityDeal).where(QuantityDeal.shop_id == shop.id))
    session.add_all(QuantityDeal(shop_id=shop.id, min_qty=q, percent=p) for q, p in rows)
    await session.flush()


def best(deals: list[QuantityDeal], count: int) -> QuantityDeal | None:
    """The highest tier `count` items reach."""
    reached = [d for d in deals if count >= d.min_qty]
    return reached[-1] if reached else None


def summary(deals: list[QuantityDeal]) -> str:
    """"2+ −5% · 3+ −10%"."""
    return " · ".join(f"{d.min_qty}+ −{d.percent}%" for d in deals)


@dataclass
class ItemsPrice:
    subtotal: Decimal  # the items at their prices
    deal: QuantityDeal | None  # the tier the item count reached
    deal_off: Decimal
    code: DiscountCode | None
    code_off: Decimal

    @property
    def after(self) -> Decimal:
        """What the items cost after both discounts; free delivery is decided on this."""
        return self.subtotal - self.deal_off - self.code_off


async def items_price(session: AsyncSession, shop: Shop, subtotal: Decimal, count: int, code: str | None,
                      user_id: int, lock: bool = False) -> ItemsPrice:
    """Raises discounts.BadCode when the code can't be used on what remains after the deal. With lock (when placing
    the order) the code's row stays locked until commit."""
    deal = best(await tiers(session, shop), count)
    deal_off = (subtotal * deal.percent / 100).quantize(CENT, rounding=ROUND_HALF_UP) if deal else Decimal(0)
    dc, code_off = None, Decimal(0)
    if code:
        dc, code_off = await discounts.quote(session, shop.id, code, subtotal - deal_off, user_id, lock=lock)
    return ItemsPrice(subtotal, deal, deal_off, dc, code_off)
