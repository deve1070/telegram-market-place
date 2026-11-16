from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CartItem, Product, ProductVariant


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
    await session.execute(delete(CartItem).where(CartItem.user_id == user_id))


async def add(session: AsyncSession, user_id: int, variant: ProductVariant) -> tuple[bool, bool]:
    """Returns (ok, cart_was_reset). A cart holds items from ONE shop only."""
    product = variant.product
    reset = False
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
    return True, reset
