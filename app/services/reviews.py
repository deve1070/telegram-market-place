from decimal import Decimal

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.utils import norm_phone
from app.models import Order, Review, Shop, ShopMember, ShopPaymentAccount, User


def stars(n: int) -> str:
    return "⭐" * max(0, min(5, int(n)))


def rating_label(shop: Shop) -> str:
    """'⭐ 4.7 (23)' or '' when the shop has no reviews yet."""
    return (
        f"⭐ {Decimal(shop.rating_avg):.1f} ({shop.rating_count})"
        if shop.rating_count
        else ""
    )


async def get_for_order(session: AsyncSession, order_id: int) -> Review | None:
    return await session.scalar(select(Review).where(Review.order_id == order_id))


def _latest_per_buyer(shop_id: int):
    """Each buyer's newest visible review of the shop: only that one counts and is listed."""
    return (
        select(Review)
        .where(Review.shop_id == shop_id, Review.status == "visible")
        .order_by(Review.buyer_id, Review.id.desc())
        .distinct(Review.buyer_id)
        .subquery()
    )


async def refresh_shop_stats(session: AsyncSession, shop_id: int) -> None:
    """rating_avg and rating_count count one vote per buyer: their newest visible review."""
    latest = _latest_per_buyer(shop_id)
    avg, count = (
        await session.execute(select(func.coalesce(func.avg(latest.c.rating), 0), func.count()))
    ).one()
    shop = await session.get(Shop, shop_id)
    shop.rating_avg, shop.rating_count = Decimal(avg).quantize(Decimal("0.01")), count


async def shop_phones(session: AsyncSession, shop_id: int) -> set[str]:
    """Every phone the shop is known by, normalized: the shop's own, its members', and wallet account numbers
    (bank account numbers don't normalize to a phone and drop out)."""
    raw = [await session.scalar(select(Shop.phone).where(Shop.id == shop_id))]
    raw += await session.scalars(
        select(User.phone).join(ShopMember, ShopMember.user_id == User.id).where(ShopMember.shop_id == shop_id)
    )
    raw += await session.scalars(
        select(ShopPaymentAccount.account_number).where(ShopPaymentAccount.shop_id == shop_id)
    )
    return {p for p in (norm_phone(r) for r in raw if r) if p}


async def can_review(session: AsyncSession, order: Order) -> str | None:
    """None when the order may be rated, otherwise why not: not_delivered, already, own_shop (the buyer works for
    the shop) or shop_phone (the order used a phone the shop is known by)."""
    if order.status != "delivered":
        return "not_delivered"
    if await get_for_order(session, order.id):
        return "already"
    if await session.scalar(
        select(ShopMember.id).where(ShopMember.shop_id == order.shop_id, ShopMember.user_id == order.buyer_id)
    ):
        return "own_shop"
    phone = norm_phone(order.phone or "")
    if phone and phone in await shop_phones(session, order.shop_id):
        return "shop_phone"
    return None


async def add_review(
    session: AsyncSession, order: Order, rating: int, comment: str | None = None
) -> Review | None:
    """Rates the order once, when can_review allows it. Returns None when not allowed."""
    if not 1 <= rating <= 5 or await can_review(session, order):
        return None
    review = Review(
        order_id=order.id,
        shop_id=order.shop_id,
        buyer_id=order.buyer_id,
        rating=rating,
        comment=comment,
    )
    session.add(review)
    await session.flush()
    await refresh_shop_stats(session, order.shop_id)
    return review


async def hide_member_reviews(session: AsyncSession, shop_id: int, user_id: int) -> None:
    """A person who starts working for the shop: their reviews of it stop counting."""
    res = await session.execute(
        update(Review)
        .where(Review.shop_id == shop_id, Review.buyer_id == user_id, Review.status == "visible")
        .values(status="hidden")
    )
    if res.rowcount:
        await refresh_shop_stats(session, shop_id)


async def list_reviews(
    session: AsyncSession, shop_id: int, limit: int = 5
) -> list[tuple[Review, User]]:
    """The reviews that count (each buyer's newest), newest first."""
    latest = _latest_per_buyer(shop_id)
    rows = await session.execute(
        select(Review, User)
        .join(latest, latest.c.id == Review.id)
        .join(User, User.id == Review.buyer_id)
        .order_by(Review.id.desc())
        .limit(limit)
    )
    return [(r, u) for r, u in rows.all()]
