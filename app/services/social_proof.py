""""Sold" counts and the shop's stars, shown on channel posts, inline results, the chat's product card and the app.

Sold = the quantities of a product in orders that went through (orders.SALE_STATUSES: not cancelled, refused or
left unpaid). It is shown from SHOW_FROM; from 10 it is rounded down to a step ("10+", "50+", ...), so a busy
product's channel post is edited only when it crosses a step, not on every sale. Stars are the shop's rating,
shown from STARS_FROM reviews."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.i18n import t
from app.models import Order, OrderItem, Shop
from app.services.orders import SALE_STATUSES

SHOW_FROM = 3
STARS_FROM = 3
STEPS = (1000, 500, 100, 50, 10)


async def sold_counts(session: AsyncSession, product_ids) -> dict[int, int]:
    ids = list(product_ids)
    if not ids:
        return {}
    rows = await session.execute(
        select(OrderItem.product_id, func.sum(OrderItem.qty))
        .join(Order, Order.id == OrderItem.order_id)
        .where(OrderItem.product_id.in_(ids), Order.status.in_(SALE_STATUSES))
        .group_by(OrderItem.product_id)
    )
    return {pid: int(n) for pid, n in rows}


def shown(sold: int) -> tuple[int, bool] | None:
    """(number to show, whether it is rounded down: "50+"), or None below SHOW_FROM."""
    if sold < SHOW_FROM:
        return None
    for step in STEPS:
        if sold >= step:
            return step, True
    return sold, False


def line(sold: int, shop: Shop, lang: str) -> str:
    """"🔥 50+ sold · ⭐ 4.8 (23)", either part left out below its threshold; "" when there's nothing to show."""
    parts = []
    s = shown(sold)
    if s:
        parts.append(t("proof_sold_plus" if s[1] else "proof_sold", lang, n=s[0]))
    if shop.rating_count >= STARS_FROM:
        parts.append(f"⭐ {float(shop.rating_avg):.1f} ({shop.rating_count})")
    return " · ".join(parts)
