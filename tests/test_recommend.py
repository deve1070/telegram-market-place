"""Buyer events and "often bought together": views and cart additions are recorded per buyer; products shared by at
least two sale orders appear as buttons on the product card; hidden or sold-out ones and cancelled orders don't count."""

import asyncio
import os
from datetime import datetime, timedelta
from decimal import Decimal

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
OWNER, BUYER = 9801, 9802


def test_recommend():
    asyncio.run(_run())


async def _run():
    from sqlalchemy import select

    from app.bot.main import prepare_database
    from app.core.db import engine, session_factory
    from app.models import Order, OrderItem, ProductEvent, Shop, User
    from app.services import events, recommend
    from tests.factories import make_product, reset_database
    from tests.harness import Tg

    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        owner = User(telegram_id=OWNER, name="O", language="en")
        buyer = User(telegram_id=BUYER, name="B", language="en")
        s.add_all([owner, buyer])
        await s.flush()
        shop = Shop(owner_id=owner.id, slug="rs", name="Rec Shop", phone="+251911000021", city="X", status="active")
        s.add(shop)
        await s.flush()
        coffee, cups, kettle, filters, old = (
            make_product(shop_id=shop.id, title=t, price=100, stock=5)
            for t in ("Coffee beans", "Coffee cups", "Kettle", "Paper filters", "Old pot"))
        filters.variants[0].stock = 0  # sold out: not suggested
        old.status = "hidden"
        s.add_all([coffee, cups, kettle, filters, old])
        await s.flush()

        async def order(code, status, products, days_ago=1):
            o = Order(code=code, buyer_id=buyer.id, shop_id=shop.id, phone="+251922334455", subtotal=Decimal(1),
                      total=Decimal(1), status=status, created_at=datetime.utcnow() - timedelta(days=days_ago))
            s.add(o)
            await s.flush()
            s.add_all([OrderItem(order_id=o.id, product_id=p.id, variant_id=p.variants[0].id, title=p.title,
                                 price=Decimal(100), qty=1) for p in products])

        await order("R-1", "delivered", [coffee, cups, kettle, filters, old])
        await order("R-2", "accepted", [coffee, cups, filters, old])
        await order("R-3", "delivered", [coffee, kettle])
        await order("R-4", "cancelled", [coffee, kettle])  # not a sale
        await order("R-5", "delivered", [coffee, kettle], days_ago=400)  # too old
        await s.commit()
        ids = {p.title: p.id for p in (coffee, cups, kettle)}

    async with session_factory() as s:
        together = [p.title for p in await recommend.bought_together(s, ids["Coffee beans"])]
        assert together == ["Coffee cups", "Kettle"]  # 2 shared orders each; filters sold out, the pot hidden
        assert [p.title for p in await recommend.bought_together(s, ids["Kettle"])] == ["Coffee beans"]

    tg = Tg()
    try:
        # the product card offers them, and opening the card records a view
        await tg.say(BUYER, "/start p_%d" % ids["Coffee beans"])
        buttons = [b["text"] for b in tg._buttons(tg.last_call(BUYER, "SendMessage"))]
        assert "🛍 Often bought with: Coffee cups" in buttons and "🛍 Often bought with: Kettle" in buttons
        await tg.press(BUYER, "Often bought with: Kettle")
        assert "Kettle" in tg.last(BUYER)
        await tg.press(BUYER, "Add to cart")
        async with session_factory() as s:
            got = (await s.execute(select(ProductEvent.product_id, ProductEvent.kind).order_by(ProductEvent.id))).all()
        assert got == [(ids["Coffee beans"], "view"), (ids["Kettle"], "view"), (ids["Kettle"], "cart")]

        # after PERSONAL_DAYS the buyer is replaced by a visit number: one per buyer and day, new events untouched
        old_day = datetime.utcnow() - timedelta(days=events.PERSONAL_DAYS + 3)
        async with session_factory() as s:
            rows = (await s.scalars(select(ProductEvent).order_by(ProductEvent.id))).all()
            rows[0].created_at = old_day
            rows[1].created_at = old_day + timedelta(minutes=5)  # same buyer, same day: same visit
            s.add(ProductEvent(user_id=rows[0].user_id, product_id=ids["Coffee cups"], kind="view",
                               created_at=old_day - timedelta(days=1)))  # same buyer, another day
            await s.commit()
        async with session_factory() as s:
            await events.anonymize_old(s)
            await s.commit()
            rows = (await s.scalars(select(ProductEvent).order_by(ProductEvent.id))).all()
        assert len(rows) == 4  # nothing deleted
        same_day, other_day, recent = rows[:2], rows[3], rows[2]
        assert all(r.user_id is None and r.visit for r in (*same_day, other_day))
        assert same_day[0].visit == same_day[1].visit != other_day.visit
        assert recent.user_id is not None and recent.visit is None
    finally:
        await tg.bot.session.close()
        await engine.dispose()
