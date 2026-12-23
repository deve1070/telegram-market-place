"""Flash sales: a sale price with an end time.

The seller gives variants an old price (compare_at_price, shown crossed out) and the product an end time
(Product.sale_ends_at). Once it passes, the background loop gives each variant its old price back and clears the
end time; channel posts then update through their signature check like any other price change."""

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import localtime
from app.i18n import t
from app.models import Product

MAX_AHEAD = timedelta(days=30)


class Invalid(ValueError):
    """The end time is in the past, too far ahead, or the product has no old price to go back to."""


def on_sale(p: Product) -> bool:
    return any(v.compare_at_price is not None for v in p.variants)


def set_end(p: Product, ends_utc: datetime | None) -> None:
    if ends_utc is not None:
        now = localtime.utcnow()
        if not now < ends_utc <= now + MAX_AHEAD or not on_sale(p):
            raise Invalid()
    p.sale_ends_at = ends_utc


def keep_consistent(p: Product) -> None:
    """After the seller edits prices: no old price left means there's no sale to end."""
    if not on_sale(p):
        p.sale_ends_at = None


async def end_due(session: AsyncSession) -> int:
    """End every flash sale whose time has come. Returns how many products went back to their old prices."""
    due = (await session.scalars(select(Product).where(Product.sale_ends_at <= localtime.utcnow()))).all()
    for p in due:
        for v in p.variants:
            if v.compare_at_price is not None:
                v.price, v.compare_at_price = v.compare_at_price, None
        p.sale_ends_at = None
    return len(due)


def label(p: Product, lang: str) -> str:
    """"⏰ Sale ends 25/12 20:00" (local time) while a flash sale runs, else ""."""
    if p.sale_ends_at is None or not on_sale(p):
        return ""
    return t("sale_ends", lang, when=localtime.short(p.sale_ends_at))
