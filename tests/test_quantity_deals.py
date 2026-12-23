"""Quantity deals: the seller's tiers, the deal before the discount code, free delivery on what remains, and the
deal on the chat summary, the order card, channel posts and the app."""

import asyncio
import os
from decimal import Decimal

import pytest
from aiohttp.test_utils import TestClient, TestServer

from tests.test_webapp import make_init_data

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
OWNER, FREE_OWNER, BUYER, BUYER2 = 9601, 9602, 9603, 9604


def test_quantity_deals():
    asyncio.run(_run())


async def _run():
    from app.bot import server
    from app.bot.main import prepare_database
    from app.bot.views import order_text
    from app.core.db import engine, session_factory
    from app.models import DeliveryZone, DiscountCode, Order, OrderItem, Product, Shop, User
    from app.services import cart, channels, social_proof
    from tests.factories import make_product, on_plan, reset_database
    from tests.harness import Tg

    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        users = [User(telegram_id=i, name="U", language="en") for i in (OWNER, FREE_OWNER, BUYER, BUYER2)]
        s.add_all(users)
        await s.flush()
        shop = on_plan(Shop(owner_id=users[0].id, slug="qd", name="Deal Shop", phone="+251911223344", city="A",
                            status="active", free_delivery_over=Decimal(2500)), "basic")
        free = Shop(owner_id=users[1].id, slug="qf", name="Free Shop", phone="+251911223355", city="A", status="active")
        s.add_all([shop, free])
        await s.flush()
        cup = make_product(shop_id=shop.id, title="Cup", price=1000, stock=20)
        s.add(cup)
        s.add(DiscountCode(shop_id=shop.id, code="TEN", kind="percent", value=10, min_subtotal=2600))
        await s.commit()
        shop_id, cup_id, cup_vid = shop.id, cup.id, cup.variants[0].id

    tg = Tg()
    app = server.create_app(tg.bot, tg.dp, secret="s" * 20, path="/webhook/" + "s" * 20)
    client = TestClient(TestServer(app))
    await client.start_server()

    async def call(method, path, uid, body=None):
        r = await client.request(method, path, json=body, headers={"X-Telegram-Init-Data": make_init_data(uid)})
        return r.status, await r.json()

    try:
        # ---- setting the tiers
        assert (await call("PATCH", "/api/seller/shop", FREE_OWNER, {"deals": [{"min_qty": 2, "percent": 5}]}))[0] == 402
        assert (await call("PATCH", "/api/seller/shop", FREE_OWNER, {"deals": []}))[0] == 200  # switching off is free
        for bad in ([{"min_qty": 1, "percent": 5}], [{"min_qty": 2, "percent": 51}],
                    [{"min_qty": 2, "percent": 10}, {"min_qty": 3, "percent": 5}],
                    [{"min_qty": 2, "percent": 5}, {"min_qty": 2, "percent": 10}],
                    [{"min_qty": q, "percent": q} for q in (2, 3, 4, 5)], "x"):
            st, d = await call("PATCH", "/api/seller/shop", OWNER, {"deals": bad})
            assert (st, d.get("error")) == (400, "deals"), bad
        st, d = await call("PATCH", "/api/seller/shop", OWNER,
                           {"deals": [{"min_qty": "3", "percent": "10"}, {"min_qty": 2, "percent": 5}]})
        assert d["shop"]["deals"] == [{"min_qty": 2, "percent": 5}, {"min_qty": 3, "percent": 10}]

        # ---- the app: shop page tiers and the price preview
        st, d = await call("GET", f"/api/shops/{shop_id}", BUYER)
        assert d["deals"] == [{"min_qty": 2, "percent": 5}, {"min_qty": 3, "percent": 10}]
        p = lambda q: f"/api/shops/{shop_id}/price?subtotal={q * 1000}&qty={q}"  # noqa: E731
        assert (await call("GET", p(1), BUYER))[1] == {"deal_percent": None, "deal": 0.0, "code": None, "discount": 0.0}
        assert (await call("GET", p(3), BUYER))[1] == {"deal_percent": 10, "deal": 300.0, "code": None, "discount": 0.0}
        # the code's minimum (2,600) is checked against what remains after the deal: 3 cups = 2,700
        assert (await call("GET", p(3) + "&code=ten", BUYER))[1] == {"deal_percent": 10, "deal": 300.0, "code": "TEN", "discount": 270.0}
        st, d = await call("GET", p(2) + "&code=ten", BUYER)  # 2,000 - 5% = 1,900 < 2,600
        assert (st, d["error"]) == (409, "code_min")

        # ---- placing the order: deal 300, then code 270 on 2,700; 2,430 is under free delivery (2,500)
        async with session_factory() as s:
            s.add(DeliveryZone(shop_id=shop_id, name="Bole", fee=100))
            await s.commit()
        st, d = await call("GET", f"/api/shops/{shop_id}", BUYER)
        zone_id = d["zones"][0]["id"]
        body = {"shop_id": shop_id, "items": [{"variant_id": cup_vid, "qty": 3}], "phone": "0922334455",
                "address": "Bole", "method": "cod", "discount_code": "TEN", "zone_id": zone_id}
        st, d = await call("POST", "/api/checkout", BUYER, body)
        assert st == 200, d
        assert d["order"]["total"] == 2530.0
        async with session_factory() as s:
            order = await s.get(Order, d["order"]["id"])
            assert (order.deal_percent, order.deal_discount, order.discount, order.delivery_fee) == (10, 300, 270, 100)
            from sqlalchemy import select
            items = (await s.scalars(select(OrderItem).where(OrderItem.order_id == order.id))).all()
            card = order_text(order, items, "en")
            assert "🛍 Quantity deal −10%: −300.00 ETB" in card and "−270.00 ETB" in card

            # ---- channel posts and the chat card list the tiers
            cup = await s.get(Product, cup_id)
            shop = await s.get(Shop, shop_id)
            caption = channels.render(cup, shop, "en", "testbot", await social_proof.load(s, [cup]))[0]
            assert "🛍 Buy more, pay less: 2+ −5% · 3+ −10%" in caption

            # ---- the chat order summary: 2 cups reach the 5% tier
            buyer2 = await s.scalar(select(User).where(User.telegram_id == BUYER2))
            await cart.replace(s, buyer2.id, [(cup.variants[0], 2)])
            await s.commit()
        await tg.say(BUYER2, "🛒 Cart")
        await tg.press(BUYER2, "Checkout")
        await tg.say(BUYER2, "0922334455")
        await tg.say(BUYER2, "✍️ Skip, I'll type my address")
        await tg.say(BUYER2, "Bole, near Edna Mall")
        await tg.press(BUYER2, "Bole")  # the delivery zone
        summary = tg.last(BUYER2)
        # 2,000 − 100 = 1,900 is under free delivery, so the zone's 100 is added: 2,000
        assert "🛍 Quantity deal −5%: −100.00 ETB" in summary and "Bole — 100.00 ETB" in summary, summary
    finally:
        await client.close()
        await engine.dispose()
