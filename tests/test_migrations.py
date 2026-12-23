"""Migrations: an empty database is brought to the latest revision and then matches the models exactly, so a model
change without its migration fails here. A database created before migrations existed is recorded at the baseline."""

import asyncio
import os

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")


def test_migrations():
    asyncio.run(_run())


async def _run():
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    from alembic.script import ScriptDirectory
    from alembic.config import Config
    from sqlalchemy import text

    from app.core.db import _MIGRATIONS, BASELINE, Base, engine, init_db
    from tests.factories import reset_database

    cfg = Config()
    cfg.set_main_option("script_location", str(_MIGRATIONS))
    head = ScriptDirectory.from_config(cfg).get_current_head()

    def state(conn):
        ctx = MigrationContext.configure(conn, opts={"compare_type": True})
        return ctx.get_current_revision(), compare_metadata(ctx, Base.metadata)

    try:
        # ---- empty database -> latest revision, identical to the models
        await reset_database()
        async with engine.connect() as c:
            rev, diff = await c.run_sync(state)
        assert rev == head
        assert diff == [], f"models and migrations differ (add a migration): {diff}"

        # ---- running again changes nothing
        await init_db()
        async with engine.connect() as c:
            assert (await c.run_sync(state))[0] == head

        # ---- a database made by the version before migrations: the baseline tables, no Alembic record
        def to_baseline(conn):
            from alembic import command

            cfg.attributes["connection"] = conn
            command.upgrade(cfg, BASELINE)

        async with engine.begin() as c:
            await c.execute(text("DROP SCHEMA public CASCADE"))
            await c.execute(text("CREATE SCHEMA public"))
            await c.run_sync(to_baseline)
            await c.execute(text("DROP TABLE alembic_version"))
            await c.execute(text("INSERT INTO categories (name_en, name_am) VALUES ('Kept', 'Kept')"))
            await c.execute(text("INSERT INTO users (telegram_id, name) VALUES (1, 'Owner')"))
            await c.execute(text(
                "INSERT INTO shops (owner_id, slug, name, description, phone, city, status, verified, accept_cod,"
                " rating_avg, rating_count, plan_key, plan_reminded, address, hours, policy, links)"
                " VALUES (1, 'old', 'Old', '', '+251911000000', 'A', 'active', false, true, 0, 0, 'free', false,"
                " '', '', '', '{}')"
            ))
        await init_db()
        async with engine.connect() as c:
            rev, diff = await c.run_sync(state)
            kept = (await c.execute(text("SELECT name_en FROM categories"))).scalars().all()
            owners = (await c.execute(text("SELECT shop_id, user_id, role FROM shop_members"))).all()
        assert BASELINE <= rev == head and diff == [] and kept == ["Kept"]  # recorded, data untouched
        assert [tuple(r) for r in owners] == [(1, 1, "owner")]  # existing owners became their shops' members
    finally:
        await engine.dispose()
