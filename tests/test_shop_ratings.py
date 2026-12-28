"""Shop ratings (docs/dev_plans/shop_ratings.md): only real buyers of a delivered order rate; the shop's own people
and orders using the shop's phones are refused; one vote per buyer; a buyer who joins as staff stops counting;
migration 0029 gives the same numbers as the live rule."""

import asyncio
import os
from decimal import Decimal

import pytest
from aiohttp.test_utils import TestClient, TestServer

from tests.test_webapp import make_init_data

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
OWNER, STAFF, BUYER, SECOND, HELPER = 9821, 9822, 9823, 9824, 9825


def test_shop_ratings():
    asyncio.run(_run())


async def _run():
    from sqlalchemy import text

    from app.bot import delivery, server
    from app.bot.main import prepare_database
    from app.core.db import engine, session_factory
    from app.models import Order, Review, Shop, ShopMember, ShopPaymentAccount, StaffInvite, User
    from app.services import members, reviews
    from tests.factories import on_plan, reset_database
    from tests.harness import Tg

    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        users = {
            tid: User(telegram_id=tid, name=n, language="en", phone=ph)
            for tid, n, ph in [(OWNER, "Owner", "0911000001"), (STAFF, "Staff", None), (BUYER, "Buyer", None),
                               (SECOND, "Second", None), (HELPER, "Helper", None)]
        }
        s.add_all(users.values())
        await s.flush()
        shop = Shop(owner_id=users[OWNER].id, slug="rt", name="Rate Shop", phone="+251911223344", city="Addis",
                    status="active")
        on_plan(shop, "pro")
        s.add(shop)
        await s.flush()
        s.add(ShopMember(shop_id=shop.id, user_id=users[STAFF].id, role="staff"))
        s.add(ShopPaymentAccount(shop_id=shop.id, provider="telebirr", account_number="0933445566",
                                 holder_name="Owner"))
        s.add(ShopPaymentAccount(shop_id=shop.id, provider="cbe", account_number="1000123456789",
                                 holder_name="Owner"))
        await s.commit()
        shop_id = shop.id
        uid = {tid: u.id for tid, u in users.items()}

    async def new_order(code, tid, phone="+251922000000", status="delivered"):
        async with session_factory() as s:
            o = Order(code=code, buyer_id=uid[tid], shop_id=shop_id, phone=phone, subtotal=100, total=100,
                      status=status)
            s.add(o)
            await s.commit()
            return o.id

    async def reason(oid):
        async with session_factory() as s:
            return await reviews.can_review(s, await s.get(Order, oid))

    async def stats():
        async with session_factory() as s:
            sh = await s.get(Shop, shop_id)
            return sh.rating_avg, sh.rating_count

    tg = Tg()
    app = server.create_app(tg.bot, tg.dp, secret="s" * 20, path="/webhook/" + "s" * 20)
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        # ---- the shop's own people: no prompt, the button is refused, the Mini App refuses
        own = await new_order("RT1", OWNER)
        staff = await new_order("RT2", STAFF)
        assert await reason(own) == "own_shop" and await reason(staff) == "own_shop"
        async with session_factory() as s:
            await delivery.after_confirmed(tg.bot, s, await s.get(Order, own))
        assert not tg.find_button(OWNER, "5⭐")
        await tg.click(STAFF, f"rate:{staff}:5")
        assert "it is your own" in tg.alerts(STAFF)[-1]
        r = await client.post(f"/api/orders/{own}/review", json={"rating": 5},
                              headers={"X-Telegram-Init-Data": make_init_data(OWNER)})
        assert r.status == 409
        r = await client.get("/api/orders", headers={"X-Telegram-Init-Data": make_init_data(OWNER)})
        assert [o["can_review"] for o in (await r.json())["orders"] if o["id"] == own] == [False]

        # ---- a second account using a phone the shop is known by, in any format
        for code, phone in [("RT3", "0911223344"), ("RT4", "+251911000001"), ("RT5", "251933445566")]:
            assert await reason(await new_order(code, SECOND, phone=phone)) == "shop_phone", phone
        assert await reason(await new_order("RT6", SECOND, phone="1000123456789")) is None  # a bank number

        # ---- one vote per buyer: the newest counts, the list shows one entry
        first, second = await new_order("RT7", BUYER), await new_order("RT8", BUYER)
        assert await reason(await new_order("RT9", BUYER, status="shipped")) == "not_delivered"
        await tg.click(BUYER, f"rate:{first}:1")
        assert await stats() == (Decimal("1.00"), 1)
        await tg.click(BUYER, f"rate:{first}:5")
        assert "already reviewed" in tg.alerts(BUYER)[-1]
        await tg.click(BUYER, f"rate:{second}:5")
        assert await stats() == (Decimal("5.00"), 1)
        async with session_factory() as s:
            listed = await reviews.list_reviews(s, shop_id)
        assert [r.rating for r, _u in listed] == [5]

        async with session_factory() as s:
            assert await reviews.add_review(s, await s.get(Order, await new_order("RT10", HELPER)), 3)
            await s.commit()
        assert await stats() == (Decimal("4.00"), 2)

        # ---- a buyer who joins as staff stops counting
        async with session_factory() as s:
            s.add(StaffInvite(shop_id=shop_id, token="tok-rt", role="staff",
                              expires_at=members.utcnow() + members.INVITE_VALID))
            await s.commit()
        async with session_factory() as s:
            await members.accept_invite(s, "tok-rt", await s.get(User, uid[HELPER]), "staff")
            await s.commit()
        assert await stats() == (Decimal("5.00"), 1)

        # ---- migration 0029 gives the same numbers, and hides older rule-breaking reviews
        async with session_factory() as s:
            s.add(Review(order_id=own, shop_id=shop_id, buyer_id=uid[OWNER], rating=5))
            await s.execute(text("UPDATE shops SET rating_avg = 0, rating_count = 0"))
            await s.commit()
        async with engine.begin() as conn:
            await conn.run_sync(_run_migration)
        assert await stats() == (Decimal("5.00"), 1)
        async with session_factory() as s:
            assert (await s.get(Review, (await reviews.get_for_order(s, own)).id)).status == "hidden"
    finally:
        await client.close()
        await engine.dispose()


def _run_migration(conn):
    import importlib

    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    mod = importlib.import_module("app.migrations.versions.0029_review_rules")
    with Operations.context(MigrationContext.configure(conn)):
        mod.upgrade()
