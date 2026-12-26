"""Building test data the way the app does: every product has at least one variant holding its price and stock."""

from decimal import Decimal


def make_product(price, stock=1, **kw):
    """A product without options: its single variant carries `price` and `stock`."""
    from app.models import Product
    from app.services import variants

    kw.setdefault("options", [])
    kw.setdefault("attributes", {})
    p = Product(variants=[], photos=kw.pop("photos", []), **kw)
    variants.set_single(p, Decimal(str(price)), stock)
    return p


async def reset_database():
    """An empty database brought up to date by the migrations, as a fresh deployment would have it. Dropping the
    whole schema also removes Alembic's record, which drop_all would leave behind."""
    from sqlalchemy import text

    from app.core.db import engine, init_db

    await engine.dispose()  # drop pooled connections made in another test's event loop
    async with engine.begin() as c:
        await c.execute(text("DROP SCHEMA public CASCADE"))
        await c.execute(text("CREATE SCHEMA public"))
    await init_db()


def on_plan(shop, key="pro", days=30):
    """Put a (new) shop on a paid plan, as if it had paid."""
    from datetime import datetime, timedelta, timezone

    shop.plan_key = key
    shop.plan_expires_at = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(days=days)
    return shop
