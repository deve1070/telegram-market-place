"""The lines under a product that help it sell: its "sold" count, the shop's stars and the shop's quantity deals.
Shown on channel posts, inline results and the chat's product card (the app gets the same facts as JSON).

Sold = the quantities of a product in orders that went through (orders.SALE_STATUSES: not cancelled, refused or
left unpaid). It is shown from SHOW_FROM; from 10 it is rounded down to a step ("10+", "50+", ...), so a busy
product's channel post is edited only when it crosses a step, not on every sale. Stars are the shop's rating,
shown from STARS_FROM reviews."""

from dataclasses import dataclass, field

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.i18n import t
from app.models import Order, OrderItem, Product, QuantityDeal, Shop
from app.services import deals as deals_svc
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


@dataclass
class Facts:
    """What `lines` needs for a batch of products, loaded with one query each."""
    sold: dict[int, int] = field(default_factory=dict)  # product id -> items sold
    deals: dict[int, list[QuantityDeal]] = field(default_factory=dict)  # shop id -> tiers (none: not listed)


async def load(session: AsyncSession, products: list[Product]) -> Facts:
    shops = {p.shop_id for p in products}
    deals = {}
    for shop_id in shops:
        tiers = await deals_svc.tiers(session, await session.get(Shop, shop_id))
        if tiers:
            deals[shop_id] = tiers
    return Facts(await sold_counts(session, {p.id for p in products}), deals)


def lines(facts: Facts, product: Product, shop: Shop, lang: str) -> list[str]:
    """["🔥 50+ sold · ⭐ 4.8 (23)", "🛍 Buy more, pay less: 3+ −10%"]; each left out when there's nothing to show."""
    out, parts = [], []
    s = shown(facts.sold.get(product.id, 0))
    if s:
        parts.append(t("proof_sold_plus" if s[1] else "proof_sold", lang, n=s[0]))
    if shop.rating_count >= STARS_FROM:
        parts.append(f"⭐ {float(shop.rating_avg):.1f} ({shop.rating_count})")
    if parts:
        out.append(" · ".join(parts))
    if facts.deals.get(shop.id):
        out.append(t("deals_line", lang, deals=deals_svc.summary(facts.deals[shop.id])))
    return out
