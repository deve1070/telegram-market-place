"""Saved-address rules: dedupe, pins, the 5-address limit, default handling, ownership."""

import asyncio
import os

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")


def test_address_book():
    asyncio.run(_run())


async def _run():
    from app.core.db import Base, engine, init_db, session_factory
    from app.models import User
    from app.services import addresses as ad

    await engine.dispose()
    async with engine.begin() as c:
        await c.run_sync(Base.metadata.drop_all)
    await init_db()
    try:
        async with session_factory() as s:
            u1, u2 = User(telegram_id=1, name="A"), User(telegram_id=2, name="B")
            s.add_all([u1, u2])
            await s.flush()

            assert await ad.save_address(s, u1, "   ", 1, 1) == (
                None,
                False,
            )  # nothing to save
            bole, created = await ad.save_address(
                s, u1, "Bole, near Edna Mall", 9.01, 38.76
            )
            assert created and bole.is_default and (bole.lat, bole.lng) == (9.01, 38.76)

            again, created = await ad.save_address(
                s, u1, "  bole,   NEAR edna mall ", None, None
            )  # same address, typed differently, no pin
            assert (
                not created
                and again.id == bole.id
                and (again.lat, again.lng) == (9.01, 38.76)
            )  # a missing pin never erases a saved pin
            moved, _ = await ad.save_address(s, u1, "Bole, near Edna Mall", 9.02, 38.77)
            assert (moved.lat, moved.lng) == (9.02, 38.77) and len(
                await ad.list_addresses(s, u1.id)
            ) == 1  # a new pin replaces the old one

            piassa, created = await ad.save_address(
                s, u1, "Piassa", 200, 500
            )  # impossible coordinates are dropped
            assert created and piassa.lat is None and piassa.is_default
            rows = await ad.list_addresses(s, u1.id)
            assert [r.address for r in rows] == ["Piassa", "Bole, near Edna Mall"] and [
                r.is_default for r in rows
            ] == [True, False]

            for name in ("C1", "C2", "C3"):
                await ad.save_address(s, u1, name)
            rows = await ad.list_addresses(s, u1.id)
            assert len(rows) == ad.MAX_SAVED == 5
            await ad.save_address(
                s, u1, "C4"
            )  # the 6th forgets the least recently used
            rows = await ad.list_addresses(s, u1.id)
            assert (
                len(rows) == 5
                and "Bole, near Edna Mall" not in [r.address for r in rows]
                and rows[0].address == "C4"
                and rows[0].is_default
            )
            assert sum(r.is_default for r in rows) == 1

            # ownership + promotion of the next default after deleting the current one
            c4 = rows[0]
            assert (
                not await ad.delete_address(s, u2, c4.id)
                and await ad.get_address(s, u2, c4.id) is None
            )
            assert await ad.get_address(s, u1, c4.id) is not None
            assert await ad.delete_address(s, u1, c4.id)
            rows = await ad.list_addresses(s, u1.id)
            assert (
                len(rows) == 4
                and rows[0].is_default
                and sum(r.is_default for r in rows) == 1
            )
            assert not await ad.delete_address(s, u1, 999999)
            assert (
                await ad.list_addresses(s, u2.id) == []
            )  # one buyer's book never leaks into another's
    finally:
        await engine.dispose()
