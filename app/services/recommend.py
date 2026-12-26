"""Related products without a learned model (docs/dev_plans/search_and_recommendations.md, phase 5).

"Often bought together": for a product P, the other products in the same orders as P over the last WINDOW_DAYS
days, counted by the number of shared orders. Only products shared in at least MIN_ORDERS orders are shown, so
one buyer's unusual basket is not presented as a pattern."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models import Order, OrderItem, Product
from app.services.orders import SALE_STATUSES

WINDOW_DAYS = 180
MIN_ORDERS = 2
SHOWN = 3


async def bought_together(session: AsyncSession, product_id: int) -> list[Product]:
    since = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=WINDOW_DAYS)
    mine, other = aliased(OrderItem), aliased(OrderItem)
    shared = func.count(func.distinct(other.order_id))
    rows = await session.execute(
        select(other.product_id, shared)
        .join(mine, mine.order_id == other.order_id)
        .join(Order, Order.id == other.order_id)
        .where(mine.product_id == product_id, other.product_id != product_id,
               Order.status.in_(SALE_STATUSES), Order.created_at >= since)
        .group_by(other.product_id)
        .having(shared >= MIN_ORDERS)
        .order_by(shared.desc(), other.product_id)
        .limit(SHOWN * 2)  # some may be hidden or sold out now
    )
    ids = [pid for pid, _n in rows.all()]
    if not ids:
        return []
    products = {p.id: p for p in await session.scalars(
        select(Product).where(Product.id.in_(ids), Product.status == "active"))}
    return [products[i] for i in ids if i in products and products[i].total_stock > 0][:SHOWN]
