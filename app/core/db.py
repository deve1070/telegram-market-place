from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings

engine = create_async_engine(settings.database_url, pool_pre_ping=True)
session_factory = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


async def init_db() -> None:
    # MVP: auto-create tables. Switch to Alembic migrations before production.
    from app import models  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        # additive column migrations for databases created by earlier versions
        for stmt in (
            "ALTER TABLE shops ADD COLUMN IF NOT EXISTS accept_cod BOOLEAN NOT NULL DEFAULT TRUE",
            "ALTER TABLE orders ADD COLUMN IF NOT EXISTS payment_account_id INTEGER",
            "ALTER TABLE orders ADD COLUMN IF NOT EXISTS payment_deadline TIMESTAMP",
            "ALTER TABLE orders ADD COLUMN IF NOT EXISTS delivery_zone VARCHAR(60)",
            "ALTER TABLE orders ALTER COLUMN status TYPE VARCHAR(16)",
            "ALTER TABLE orders ALTER COLUMN payment_method TYPE VARCHAR(12)",
            "ALTER TABLE shops ADD COLUMN IF NOT EXISTS rating_avg NUMERIC(3,2) NOT NULL DEFAULT 0",
            "ALTER TABLE shops ADD COLUMN IF NOT EXISTS rating_count INTEGER NOT NULL DEFAULT 0",
            "ALTER TABLE shops ADD COLUMN IF NOT EXISTS plan_key VARCHAR(12) NOT NULL DEFAULT 'free'",
            "ALTER TABLE shops ADD COLUMN IF NOT EXISTS plan_expires_at TIMESTAMP",
            "ALTER TABLE shops ADD COLUMN IF NOT EXISTS plan_reminded BOOLEAN NOT NULL DEFAULT FALSE",
            "ALTER TABLE payments ALTER COLUMN order_id DROP NOT NULL",
            "ALTER TABLE payments ADD COLUMN IF NOT EXISTS invoice_id INTEGER",
            "ALTER TABLE products ADD COLUMN IF NOT EXISTS brand VARCHAR(60) NOT NULL DEFAULT ''",
            "ALTER TABLE products ADD COLUMN IF NOT EXISTS condition VARCHAR(12) NOT NULL DEFAULT 'new'",
            "ALTER TABLE products ADD COLUMN IF NOT EXISTS options JSONB NOT NULL DEFAULT '[]'",
            "ALTER TABLE products ADD COLUMN IF NOT EXISTS attributes JSONB NOT NULL DEFAULT '{}'",
            "ALTER TABLE shops ADD COLUMN IF NOT EXISTS logo_file_id VARCHAR(255)",
            "ALTER TABLE shops ADD COLUMN IF NOT EXISTS cover_file_id VARCHAR(255)",
            "ALTER TABLE shops ADD COLUMN IF NOT EXISTS address VARCHAR(200) NOT NULL DEFAULT ''",
            "ALTER TABLE shops ADD COLUMN IF NOT EXISTS hours VARCHAR(120) NOT NULL DEFAULT ''",
            "ALTER TABLE shops ADD COLUMN IF NOT EXISTS policy TEXT NOT NULL DEFAULT ''",
            "ALTER TABLE shops ADD COLUMN IF NOT EXISTS links JSONB NOT NULL DEFAULT '{}'",
        ):
            await conn.execute(text(stmt))
        # one photo per product -> product_photos: copy the old column's photos over once, then drop the column
        await conn.execute(
            text(
                """DO $$ BEGIN
                IF EXISTS (SELECT 1 FROM information_schema.columns
                           WHERE table_name = 'products' AND column_name = 'photo_file_id') THEN
                    INSERT INTO product_photos (product_id, file_id, position)
                        SELECT id, photo_file_id, 0 FROM products WHERE photo_file_id IS NOT NULL;
                    ALTER TABLE products DROP COLUMN photo_file_id;
                END IF;
                END $$"""
            )
        )
        # price + stock per product -> one variant per product (product_variants). Cart rows and order lines are
        # pointed at that variant, then the product columns go. Runs once: afterwards products.price no longer exists.
        await conn.execute(
            text(
                """DO $$ BEGIN
                IF EXISTS (SELECT 1 FROM information_schema.columns
                           WHERE table_name = 'products' AND column_name = 'price') THEN
                    INSERT INTO product_variants (product_id, option_values, price, stock, sku, position, active)
                        SELECT id, '{}', price, stock, '', 0, TRUE FROM products;
                    ALTER TABLE order_items ADD COLUMN variant_id INTEGER REFERENCES product_variants (id);
                    ALTER TABLE order_items ADD COLUMN variant_label VARCHAR(80) NOT NULL DEFAULT '';
                    UPDATE order_items oi SET variant_id = v.id FROM product_variants v WHERE v.product_id = oi.product_id;
                    ALTER TABLE order_items ALTER COLUMN variant_id SET NOT NULL;
                    ALTER TABLE cart_items ADD COLUMN variant_id INTEGER REFERENCES product_variants (id);
                    UPDATE cart_items ci SET variant_id = v.id FROM product_variants v WHERE v.product_id = ci.product_id;
                    ALTER TABLE cart_items ALTER COLUMN variant_id SET NOT NULL;
                    ALTER TABLE cart_items DROP COLUMN product_id;  -- also drops the old (user_id, product_id) unique
                    ALTER TABLE cart_items ADD CONSTRAINT cart_items_user_id_variant_id_key UNIQUE (user_id, variant_id);
                    ALTER TABLE products DROP COLUMN price;
                    ALTER TABLE products DROP COLUMN stock;
                END IF;
                END $$"""
            )
        )
