"""A database from before multi-photo products and variants is upgraded once at startup:
- each product's single photo column becomes a row in product_photos;
- each product's price and stock become its one variant, and cart rows and order lines point at that variant;
- the old columns are dropped, and running the startup again changes nothing."""

import asyncio
import os

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")


def test_legacy_schema_is_migrated():
    asyncio.run(_run())


OLD_SCHEMA = [  # turn a fresh schema back into the one the previous version created
    "DROP TABLE product_photos",
    "ALTER TABLE cart_items DROP COLUMN variant_id",
    "ALTER TABLE cart_items ADD COLUMN product_id INTEGER NOT NULL REFERENCES products (id)",
    "ALTER TABLE cart_items ADD CONSTRAINT cart_items_user_id_product_id_key UNIQUE (user_id, product_id)",
    "ALTER TABLE order_items DROP COLUMN variant_id",
    "ALTER TABLE order_items DROP COLUMN variant_label",
    "DROP TABLE product_variants",
    "ALTER TABLE products DROP COLUMN brand, DROP COLUMN condition, DROP COLUMN options, DROP COLUMN attributes",
    "ALTER TABLE shops DROP COLUMN logo_file_id, DROP COLUMN cover_file_id, DROP COLUMN address, DROP COLUMN hours,"
    " DROP COLUMN policy, DROP COLUMN links",
    "ALTER TABLE products ADD COLUMN photo_file_id VARCHAR(255)",
    "ALTER TABLE products ADD COLUMN price NUMERIC(12, 2) NOT NULL DEFAULT 0",
    "ALTER TABLE products ADD COLUMN stock INTEGER NOT NULL DEFAULT 1",
    "INSERT INTO users (telegram_id, name) VALUES (1, 'owner'), (2, 'buyer')",
    "INSERT INTO shops (owner_id, slug, name, phone, city, status, verified, accept_cod, rating_avg, rating_count,"
    " plan_key, plan_reminded, description) VALUES (1, 's', 'S', '+251911000000', 'A', 'active', false, true, 0, 0,"
    " 'free', false, '')",
    "INSERT INTO products (shop_id, title, description, status, photo_file_id, price, stock) VALUES"
    " (1, 'with', '', 'active', 'OLD1', 120.50, 7), (1, 'without', '', 'active', NULL, 9, 0)",
    "INSERT INTO cart_items (user_id, product_id, qty) VALUES (2, 1, 3)",
    "INSERT INTO orders (code, buyer_id, shop_id, phone, address_text, subtotal, delivery_fee, total, payment_method,"
    " payment_status, status, created_at) VALUES ('M-1', 2, 1, '+251922000000', 'x', 241, 0, 241, 'cod', 'unpaid',"
    " 'placed', now())",
    "INSERT INTO order_items (order_id, product_id, title, price, qty) VALUES (1, 1, 'with', 120.50, 2)",
]


async def _run():
    from sqlalchemy import select, text

    from app.core.db import Base, engine, init_db, session_factory
    from app.models import CartItem, OrderItem, Product, Shop
    from app.services import orders

    await engine.dispose()
    async with engine.begin() as c:
        await c.run_sync(Base.metadata.drop_all)
    await init_db()
    async with engine.begin() as c:
        for stmt in OLD_SCHEMA:
            await c.execute(text(stmt))
    try:
        await init_db()
        await init_db()  # running again changes nothing
        async with session_factory() as s:
            prods = {p.title: p for p in (await s.scalars(select(Product))).all()}
            assert [ph.file_id for ph in prods["with"].photos] == ["OLD1"]
            assert prods["without"].photos == []
            assert [(v.option_values, float(v.price), v.stock) for v in prods["with"].variants] == [({}, 120.5, 7)]
            assert [(float(v.price), v.stock) for v in prods["without"].variants] == [(9.0, 0)]
            assert (prods["with"].brand, prods["with"].condition, prods["with"].options) == ("", "new", [])
            shop = await s.get(Shop, prods["with"].shop_id)
            assert (shop.logo_file_id, shop.address, shop.hours, shop.policy, shop.links) == (None, "", "", "", {})
            cart_row = await s.scalar(select(CartItem))
            line = await s.scalar(select(OrderItem))
            assert cart_row.variant_id == line.variant_id == prods["with"].variants[0].id
            assert (cart_row.qty, line.variant_label) == (3, "")
            # the migrated order can still give its stock back to the variant
            order = await orders.get_order(s, line.order_id)
            await orders.set_status(s, order, "cancelled")
            assert prods["with"].variants[0].stock == 9
            await s.commit()
        async with engine.connect() as c:
            cols = (
                await c.execute(
                    text(
                        "SELECT table_name || '.' || column_name FROM information_schema.columns"
                        " WHERE table_name IN ('products', 'cart_items')"
                    )
                )
            ).scalars().all()
        assert not {"products.photo_file_id", "products.price", "products.stock", "cart_items.product_id"} & set(cols)
    finally:
        await engine.dispose()
