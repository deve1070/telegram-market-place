"""Delivery confirmation (docs/dev_plans/delivery_confirmation.md): the seller reports a delivery and the buyer is
asked; "not received" goes to the seller, who delivers again or cancels; a reminder after a day and automatic
confirmation after 3 days; an unresolved problem goes to the admins after 2 days and is settled in /disputes; the
same answers from the Mini App."""

import asyncio
import os
from datetime import timedelta

import pytest
from aiohttp.test_utils import TestClient, TestServer

from tests.test_webapp import make_init_data

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
OWNER, BUYER, ADMIN = 9811, 9812, 9001  # ADMIN_IDS=9001 in conftest


def test_delivery_confirmation():
    asyncio.run(_run())


async def _run():
    from app.bot import delivery, server
    from app.bot.main import prepare_database
    from app.core.db import engine, session_factory
    from app.models import Order, OrderItem, ProductVariant, Shop, User
    from app.services import orders
    from tests.factories import make_product, reset_database
    from tests.harness import Tg

    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        owner = User(telegram_id=OWNER, name="Owner", language="en")
        buyer = User(telegram_id=BUYER, name="Buyer", language="en")
        s.add_all([owner, buyer])
        await s.flush()
        shop = Shop(owner_id=owner.id, slug="dc", name="Confirm Shop", phone="+251911223355", city="Addis",
                    status="active")
        s.add(shop)
        await s.flush()
        lamp = make_product(shop_id=shop.id, title="Lamp", price=500, stock=10)
        s.add(lamp)
        await s.flush()
        ids = []
        for n in range(4):
            o = Order(code=f"DC{n}", buyer_id=buyer.id, shop_id=shop.id, phone="+251922000000", subtotal=500,
                      total=500, status="shipped")
            s.add(o)
            await s.flush()
            s.add(OrderItem(order_id=o.id, product_id=lamp.id, variant_id=lamp.variants[0].id, title="Lamp",
                            price=500, qty=1))
            ids.append(o.id)
        await s.commit()
        lamp_vid = lamp.variants[0].id

    tg = Tg()
    app = server.create_app(tg.bot, tg.dp, secret="s" * 20, path="/webhook/" + "s" * 20)
    client = TestClient(TestServer(app))
    await client.start_server()

    async def order(oid):
        async with session_factory() as s:
            return await s.get(Order, oid)

    async def age(oid, **fields):  # move the order's timestamps into the past
        async with session_factory() as s:
            o = await s.get(Order, oid)
            for k, delta in fields.items():
                setattr(o, k, getattr(o, k) - delta)
            await s.commit()

    async def follow_up():
        await delivery.follow_up(tg.bot, session_factory)

    async def call(method, path):
        r = await client.request(method, path, headers={"X-Telegram-Init-Data": make_init_data(BUYER)})
        return r.status, await r.json()

    try:
        a, b, c, d = ids
        # ---- the seller reports the delivery; the buyer is asked, "delivered" is not reachable directly
        await tg.say(OWNER, "/start")
        await tg.click(OWNER, f"ostat:{a}:delivered")
        assert (await order(a)).status == "shipped"
        await tg.click(OWNER, f"ostat:{a}:handed_over")
        o = await order(a)
        assert o.status == "handed_over" and o.handed_at is not None
        assert "The shop says order <b>DC0</b> was delivered. Did you receive it?" in tg.last(BUYER)
        assert tg.find_button(BUYER, "I didn't receive it")

        # ---- "not received": the seller is told with Delivered now / Cancel; the seller delivers again
        await tg.click(BUYER, f"nrecv:{a}")
        o = await order(a)
        assert o.status == "problem" and o.problem_at is not None
        assert "We told the shop that order <b>DC0</b> didn't arrive" in tg.last(BUYER)
        assert "The buyer says order <b>DC0</b> didn't arrive" in tg.last(OWNER)
        assert tg.find_button(OWNER, "Delivered now") and tg.find_button(OWNER, "Cancel")
        await tg.press(OWNER, "Delivered now")
        o = await order(a)
        assert o.status == "handed_over" and o.problem_at is None
        assert "Did you receive it?" in tg.last(BUYER)
        await tg.click(BUYER, f"recv:{a}")
        o = await order(a)
        assert (o.status, o.confirmed_by, o.payment_status) == ("delivered", "buyer", "paid")
        assert tg.find_button(BUYER, "5⭐")
        await tg.click(BUYER, f"nrecv:{a}")  # an old button on a settled order changes nothing
        assert (await order(a)).status == "delivered"

        # ---- no answer: one reminder after a day, confirmed for the buyer after 3 days
        await tg.click(OWNER, f"ostat:{b}:handed_over")
        await follow_up()
        assert (await order(b)).reminded_at is None  # too early
        await age(b, handed_at=timedelta(days=1, minutes=1))
        await follow_up()
        assert "Did you receive order <b>DC1</b>?" in tg.last(BUYER)
        n = len(tg.texts(BUYER))
        await follow_up()
        assert len(tg.texts(BUYER)) == n  # only once
        await age(b, handed_at=timedelta(days=2))
        await follow_up()
        o = await order(b)
        assert (o.status, o.confirmed_by) == ("delivered", "auto")
        assert any("Order <b>DC1</b> was marked as received" in x for x in tg.texts(BUYER))
        assert tg.find_button(BUYER, "5⭐") and any("DC1" in x and "Delivered" in x for x in tg.texts(OWNER))

        # ---- a problem left alone: admins told after 2 days, settled in /disputes
        await tg.click(OWNER, f"ostat:{c}:handed_over")
        await tg.click(BUYER, f"nrecv:{c}")
        await age(c, problem_at=timedelta(days=1))
        await tg.say(ADMIN, "/disputes")
        assert "No open disputes" in tg.last(ADMIN)  # the seller still has time
        await age(c, problem_at=timedelta(days=1, minutes=1))
        await follow_up()
        assert "Delivery problem not resolved in 2 days: order DC2" in tg.last(ADMIN)
        await tg.say(ADMIN, "/disputes")
        assert "Delivery problem" in tg.last(ADMIN) and "Confirm Shop" in tg.last(ADMIN)
        await tg.press(ADMIN, "Mark delivered")
        o = await order(c)
        assert (o.status, o.confirmed_by) == ("delivered", "admin")
        assert any("After checking, order <b>DC2</b> was marked as delivered" in x for x in tg.texts(BUYER))
        await tg.click(ADMIN, f"adm_dcan:{c}")
        assert "Already handled" in tg.alerts()[-1]

        # ---- the Mini App: the buyer reports it missing, the seller cancels, the stock goes back
        assert (await call("POST", f"/api/orders/{d}/not-received"))[0] == 409  # not reported delivered yet
        await tg.click(OWNER, f"ostat:{d}:handed_over")
        st, body = await call("GET", "/api/orders")
        mine = next(x for x in body["orders"] if x["id"] == d)
        assert mine["can_receive"] and mine["can_report"]
        assert (await call("POST", f"/api/orders/{d}/not-received"))[0] == 200
        assert (await order(d)).status == "problem"
        async with session_factory() as s:
            stock = (await s.get(ProductVariant, lamp_vid)).stock
        await tg.click(OWNER, f"ostat:{d}:cancelled")
        assert (await order(d)).status == "cancelled"
        async with session_factory() as s:
            assert (await s.get(ProductVariant, lamp_vid)).stock == stock + 1
        assert orders.CONFIRMABLE == ("shipped", "handed_over", "problem")
    finally:
        await client.close()
        await tg.bot.session.close()
        await engine.dispose()
