"""One cart per user, shared by the chat and the Mini App (which saves its cart here). A cart holds one shop's items."""

from datetime import datetime, timezone

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CartItem, Product, ProductVariant, User
from app.services import events


async def _lock(session: AsyncSession, user_id: int) -> None:
    """Every change to a cart starts by locking the user's row, so two requests changing one cart at once (the
    app saving its cart while the order is placed) run one after the other. Without it one locks a cart row and
    waits for the user row while the other holds the user row and waits for that cart row, and Postgres aborts
    one of them."""
    await session.execute(select(User.id).where(User.id == user_id).with_for_update())


async def _touch(session: AsyncSession, user_id: int) -> None:
    """The cart changed: the reminder clock starts again."""
    await session.execute(
        update(User).where(User.id == user_id)
        .values(cart_updated_at=datetime.now(timezone.utc).replace(tzinfo=None), cart_reminded=False)
    )


async def get_items(
    session: AsyncSession, user_id: int
) -> list[tuple[CartItem, ProductVariant, Product]]:
    rows = await session.execute(
        select(CartItem, ProductVariant, Product)
        .join(ProductVariant, ProductVariant.id == CartItem.variant_id)
        .join(Product, Product.id == ProductVariant.product_id)
        .where(CartItem.user_id == user_id)
        .order_by(CartItem.id)
    )
    return [(c, v, p) for c, v, p in rows.all()]


async def clear(session: AsyncSession, user_id: int) -> None:
    await _lock(session, user_id)
    await session.execute(delete(CartItem).where(CartItem.user_id == user_id))
    await _touch(session, user_id)


async def add(session: AsyncSession, user_id: int, variant: ProductVariant) -> tuple[bool, bool]:
    """Returns (ok, cart_was_reset). A cart holds items from ONE shop only."""
    product = variant.product
    reset = False
    await _lock(session, user_id)
    items = await get_items(session, user_id)
    if items and items[0][2].shop_id != product.shop_id:
        await clear(session, user_id)
        items, reset = [], True
    existing = next((c for c, v, _p in items if v.id == variant.id), None)
    new_qty = (existing.qty if existing else 0) + 1
    if product.status != "active" or not variant.active or new_qty > variant.stock:
        return False, reset
    if existing:
        existing.qty = new_qty
    else:
        session.add(CartItem(user_id=user_id, variant_id=variant.id, qty=1))
    await _touch(session, user_id)
    await events.record(session, user_id, product.id, "cart")
    return True, reset


async def replace(session: AsyncSession, user_id: int, lines: list[tuple[ProductVariant, int]]) -> None:
    """Make the cart exactly these lines (the Mini App saving its cart). Quantities are capped at the stock; lines
    from another shop than the first, switched-off variants and hidden products are dropped."""
    await _lock(session, user_id)
    await session.execute(delete(CartItem).where(CartItem.user_id == user_id))
    shop_id = None
    for v, qty in lines:
        p = v.product
        if shop_id is None:
            shop_id = p.shop_id
        qty = min(qty, v.stock)
        if p.shop_id != shop_id or p.status != "active" or not v.active or qty < 1:
            continue
        session.add(CartItem(user_id=user_id, variant_id=v.id, qty=qty))
    await session.flush()
    await _touch(session, user_id)
