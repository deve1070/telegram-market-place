"""Back-in-stock alerts (chat and app), one cart reminder per cart change (can be switched off), and the cart shared
by the chat and the Mini App."""

import asyncio
import os
from datetime import timedelta

import pytest
from aiohttp.test_utils import TestClient, TestServer

from tests.test_webapp import make_init_data

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
OWNER, BUYER, OTHER = 9101, 9102, 9103


def test_alerts_and_reminders():
    asyncio.run(_run())


async def _run():
    from decimal import Decimal

    from aiogram.exceptions import TelegramForbiddenError
    from aiogram.methods import SendMessage
    from sqlalchemy import select

    from app.bot import server
    from app.bot.main import prepare_database
    from app.core.db import engine, session_factory
    from app.models import Product, Shop, StockAlert, User
    from app.services import alerts, variants
    from tests.factories import make_product, reset_database
    from tests.harness import Tg

    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        owner = User(telegram_id=OWNER, name="Owner", language="en")
        s.add(owner)
        await s.flush()
        shop = Shop(owner_id=owner.id, slug="al", name="Alert Shop", phone="+251911223344", city="A", status="active")
        s.add(shop)
        await s.flush()
        mug = make_product(shop_id=shop.id, title="Clay mug", price=300, stock=0)
        cap = Product(shop_id=shop.id, title="Cap", options=[], attributes={}, variants=[], photos=[])
        variants.set_variants(cap, [{"name": "Color", "values": ["Red", "Blue"]}], [
            {"values": {"Color": "Red"}, "price": Decimal(200), "stock": 3, "sku": "", "active": True},
            {"values": {"Color": "Blue"}, "price": Decimal(210), "stock": 0, "sku": "", "active": True},
        ])
        lamp = make_product(shop_id=shop.id, title="Lamp", price=900, stock=2)
        s.add_all([mug, cap, lamp])
        await s.commit()
        mug_id, cap_id, lamp_id = mug.id, cap.id, lamp.id
        mug_vid, blue_vid, red_vid, lamp_vid = mug.variants[0].id, cap.variants[1].id, cap.variants[0].id, lamp.variants[0].id

    tg = Tg()
    app = server.create_app(tg.bot, tg.dp, secret="s" * 20, path="/webhook/" + "s" * 20)
    client = TestClient(TestServer(app))
    await client.start_server()

    async def call(method, path, uid, body=None):
        r = await client.request(method, path, json=body, headers={"X-Telegram-Init-Data": make_init_data(uid)})
        return r.status, await r.json()

    async def run(fn):
        async with session_factory() as s:
            n = await fn(tg.bot, s)
            await s.commit()
        return n

    async def set_stock(vid, n):
        async with session_factory() as s:
            from app.models import ProductVariant

            (await s.get(ProductVariant, vid)).stock = n
            await s.commit()

    try:
        await tg.say(BUYER, "/start")
        await tg.press(BUYER, "English")

        # ---- a sold-out product offers an alert instead of Add to cart
        await tg.say(BUYER, f"/start p_{mug_id}")
        assert not tg.find_button(BUYER, "Add to cart") and tg.find_button(BUYER, "Tell me when it's back")
        await tg.press(BUYER, "Tell me when it's back")
        assert "message you here when it's back" in tg.alerts()[-1]
        await tg.press(BUYER, "Tell me when it's back")  # twice is still one request
        # a sold-out option (chat): the Blue cap
        await tg.say(BUYER, f"/start p_{cap_id}")
        await tg.press(BUYER, "Choose options")
        await tg.press(BUYER, "Blue — sold out 🔔")
        # the app: in stock refused, hidden products refused
        assert (await call("POST", "/api/stock-alerts", OTHER, {"variant_id": red_vid}))[1]["error"] == "in_stock"
        assert (await call("POST", "/api/stock-alerts", OTHER, {"variant_id": mug_vid}))[0] == 200
        async with session_factory() as s:
            assert len((await s.scalars(select(StockAlert))).all()) == 3

        # ---- nothing is sent while still sold out; once back, each asker gets one message
        assert await run(alerts.send_back_in_stock) == 0
        await set_stock(mug_vid, 5)
        assert await run(alerts.send_back_in_stock) == 2  # BUYER and OTHER
        assert "<b>Clay mug</b> is back in stock, 300.00 ETB" in tg.last(BUYER)
        assert tg.find_button(BUYER, "Add to cart") and "Clay mug" in tg.last(OTHER)
        assert await run(alerts.send_back_in_stock) == 0  # told once
        await tg.press(BUYER, "Add to cart")  # the button in the alert works
        await set_stock(blue_vid, 1)
        await run(alerts.send_back_in_stock)
        assert "<b>Cap (Blue)</b> is back" in tg.last(BUYER)

        # ---- cart reminder: once after 24 h without changes
        async with session_factory() as s:
            u = await s.scalar(select(User).where(User.telegram_id == BUYER))
            assert u.cart_updated_at is not None and u.cart_reminded is False
        assert await run(alerts.send_cart_reminders) == 0  # too recent

        async def age_cart(uid, hours=25):
            async with session_factory() as s:
                u = await s.scalar(select(User).where(User.telegram_id == uid))
                u.cart_updated_at = alerts.utcnow() - timedelta(hours=hours)
                await s.commit()

        await age_cart(BUYER)
        assert await run(alerts.send_cart_reminders) == 1
        assert "left items in your cart" in tg.last(BUYER)
        assert await run(alerts.send_cart_reminders) == 0  # once per cart change
        await tg.press(BUYER, "Open my cart")
        assert "Clay mug" in tg.last(BUYER)
        # changing the cart starts the clock again
        await tg.say(BUYER, f"/start p_{lamp_id}")
        await tg.press(BUYER, "Add to cart")
        await age_cart(BUYER)
        assert await run(alerts.send_cart_reminders) == 1
        await tg.press(BUYER, "Stop these reminders")
        assert "no more cart reminders" in tg.alerts()[-1]
        await tg.say(BUYER, f"/start p_{lamp_id}")
        await tg.press(BUYER, "Add to cart")
        await age_cart(BUYER)
        assert await run(alerts.send_cart_reminders) == 0
        # a buyer who stopped the bot is not retried every minute
        await call("PUT", "/api/cart", OTHER, {"items": [{"variant_id": lamp_vid, "qty": 1}]})
        await age_cart(OTHER)
        tg.session.fail_next["SendMessage"] = TelegramForbiddenError(method=SendMessage(chat_id=OTHER, text="x"),
                                                                     message="Forbidden: bot was blocked by the user")
        await run(alerts.send_cart_reminders)
        assert await run(alerts.send_cart_reminders) == 0

        # ---- one cart for the chat and the app
        st, c = await call("GET", "/api/cart", BUYER)
        assert {(i["title"], i["qty"]) for i in c["items"]} == {("Clay mug", 1), ("Lamp", 2)}
        st, c = await call("PUT", "/api/cart", BUYER, {"items": [{"variant_id": lamp_vid, "qty": 9}, {"variant_id": red_vid, "qty": 1}]})
        assert [(i["title"], i["label"], i["qty"]) for i in c["items"]] == [("Lamp", "", 2), ("Cap", "Red", 1)]  # capped at stock
        await tg.say(BUYER, "🛒 Cart")
        assert "Lamp × 2" in tg.last(BUYER) and "Cap (Red) × 1" in tg.last(BUYER)  # the chat sees the app's cart
        st, c = await call("PUT", "/api/cart", BUYER, {"items": []})
        assert c == {"shop_id": None, "shop_name": "", "items": []}
    finally:
        await client.close()
        await engine.dispose()
