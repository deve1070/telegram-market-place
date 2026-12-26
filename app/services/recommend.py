"""Related products without a learned model (docs/dev_plans/search_and_recommendations.md, phases 5 and 6).

"Often bought together": for a product P, the other products in the same orders as P over the last WINDOW_DAYS
days, counted by the number of shared orders. Only products shared in at least MIN_ORDERS orders are shown, so
one buyer's unusual basket is not presented as a pattern.

"Similar": the products nearest in meaning (semantic.nearest over the Cloudflare vectors), first in the same shop,
then, behind a button, in other shops. A product without a vector yet has no similar products."""

from dataclasses import dataclass, field

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models import Order, OrderItem, Product, Shop
from app.services import semantic
from app.services.orders import SALE_STATUSES

WINDOW_DAYS = 180
MIN_ORDERS = 2
SHOWN = 3  # products per kind of suggestion on a card
ELSEWHERE = 8  # products listed by "More like this in other shops"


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


async def _shown(session: AsyncSession, ids: list[int], limit: int) -> list[tuple[Product, Shop]]:
    """The first `limit` of ids, in order, that a buyer can see and buy now."""
    if not ids:
        return []
    rows = {p.id: (p, s) for p, s in (await session.execute(
        select(Product, Shop).join(Shop, Shop.id == Product.shop_id)
        .where(Product.id.in_(ids), Product.status == "active", Shop.status == "active"))).all()}
    return [rows[i] for i in ids if i in rows and rows[i][0].total_stock > 0][:limit]


async def similar_elsewhere(session: AsyncSession, product: Product, limit: int = ELSEWHERE) -> list[tuple[Product, Shop]]:
    await semantic.refresh(session)
    vec = semantic.vector_of(product.id)
    if vec is None:
        return []
    near = semantic.nearest(vec, limit * 3, other_shops_than=product.shop_id)
    return await _shown(session, [pid for pid, _sim in near], limit)


@dataclass
class Related:
    together: list[Product] = field(default_factory=list)  # often bought with it
    similar: list[Product] = field(default_factory=list)  # nearest in meaning, same shop
    elsewhere: bool = False  # similar products exist in other shops


async def related(session: AsyncSession, product: Product) -> Related:
    """Everything a product card suggests."""
    together = await bought_together(session, product.id)
    await semantic.refresh(session)
    vec = semantic.vector_of(product.id)
    if vec is None:
        return Related(together)
    near = semantic.nearest(vec, SHOWN * 3, shop_id=product.shop_id,
                            exclude={product.id, *(p.id for p in together)})
    similar = [p for p, _s in await _shown(session, [pid for pid, _sim in near], SHOWN)]
    return Related(together, similar, bool(await similar_elsewhere(session, product, limit=1)))
