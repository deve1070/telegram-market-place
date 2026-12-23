"""Seller insights: low-stock alerts (once, again after a restock), view counting, the weekly summary (once per week,
compared with the week before), and the order export as a CSV file in the chat."""

import asyncio
import csv
import io
import os
from datetime import datetime, timedelta

import pytest
from aiohttp.test_utils import TestClient, TestServer

from tests.test_webapp import make_init_data

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
OWNER, HELPER, BUYER = 9201, 9202, 9203


def test_insights(monkeypatch):
    asyncio.run(_run(monkeypatch))


async def _run(monkeypatch):
    from decimal import Decimal

    from sqlalchemy import select

    from app.bot import server
    from app.bot.main import prepare_database
    from app.core.db import engine, session_factory
    from app.models import Order, OrderItem, Product, ProductVariant, Shop, ShopMember, User
    from app.services import insights, jobs
    from tests.factories import make_product, on_plan, reset_database
    from tests.harness import Tg

    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        owner = User(telegram_id=OWNER, name="Owner", language="en")
        helper = User(telegram_id=HELPER, name="Helper", language="am")
        buyer = User(telegram_id=BUYER, name="Hanna", language="en")
        s.add_all([owner, helper, buyer])
        await s.flush()
        shop = Shop(owner_id=owner.id, slug="ins", name="Ins Shop", phone="+251911223344", city="A", status="active")
        s.add(on_plan(shop))  # the features under test are in the paid plans
        await s.flush()
        s.add(ShopMember(shop_id=shop.id, user_id=helper.id, role="staff"))
        honey = make_product(shop_id=shop.id, title="Honey jar", price=400, stock=5)
        soap = make_product(shop_id=shop.id, title="Olive soap", price=120, stock=40)
        s.add_all([honey, soap])
        await s.commit()
        shop_id, honey_id, soap_id, buyer_id = shop.id, honey.id, soap.id, buyer.id
        honey_vid = honey.variants[0].id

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

    async def set_stock(n):
        async with session_factory() as s:
            (await s.get(ProductVariant, honey_vid)).stock = n
            await s.commit()

    try:
        # ---- low stock: told once at the threshold (2), again only after a restock
        assert await run(insights.low_stock_alerts) == 0
        await set_stock(2)
        assert await run(insights.low_stock_alerts) == 1
        assert "Running low" in tg.last(OWNER) and "Honey jar: 2" in tg.last(OWNER)
        assert "እያለቀ ነው" in tg.last(HELPER)  # each member in their own language
        assert await run(insights.low_stock_alerts) == 0
        await set_stock(1)
        assert await run(insights.low_stock_alerts) == 0  # still the same low spell
        await set_stock(10)
        await run(insights.low_stock_alerts)
        await set_stock(2)
        assert await run(insights.low_stock_alerts) == 1
        # the owner can change the threshold
        st, d = await call("PATCH", "/api/seller/shop", OWNER, {"low_stock_at": 0})
        assert d["shop"]["low_stock_at"] == 0
        assert (await call("PATCH", "/api/seller/shop", OWNER, {"low_stock_at": -1}))[1]["error"] == "low_stock_at"

        # ---- views: the chat card and the app page count
        await tg.say(BUYER, f"/start p_{honey_id}")
        await tg.say(BUYER, f"/start p_{honey_id}")
        await call("POST", f"/api/products/{honey_id}/view", BUYER)
        async with session_factory() as s:
            assert (await s.get(Product, honey_id)).views == 3

        # ---- weekly summary: this week's sales against last week's, best sellers, most viewed, low stock
        monday = datetime(2026, 12, 21, 6, 30)
        async with session_factory() as s:
            def order(code, days_ago, total, items):
                o = Order(code=code, buyer_id=buyer_id, shop_id=shop_id, phone="+251922334455", address_text="Bole",
                          subtotal=Decimal(total), total=Decimal(total), status="delivered",
                          created_at=monday - timedelta(days=days_ago))
                s.add(o)
                return o, items
            made = [order("M-1", 1, 800, [(honey_id, honey_vid, "Honey jar", 400, 2)]),
                    order("M-2", 3, 360, [(soap_id, None, "Olive soap", 120, 3)]),
                    order("M-3", 10, 400, [(honey_id, honey_vid, "Honey jar", 400, 1)])]  # the week before
            await s.flush()
            soap_vid = (await s.get(Product, soap_id)).variants[0].id
            for o, items in made:
                for pid, vid, title, price, qty in items:
                    s.add(OrderItem(order_id=o.id, product_id=pid, variant_id=vid or soap_vid, title=title,
                                    price=Decimal(price), qty=qty))
            cancelled = Order(code="M-4", buyer_id=buyer_id, shop_id=shop_id, phone="x", subtotal=999, total=999,
                              status="cancelled", created_at=monday - timedelta(days=2))
            s.add(cancelled)
            await s.commit()
        monkeypatch.setattr(jobs, "utcnow", lambda: monday)
        assert await run(insights.weekly_summaries) == 2  # owner and helper
        summary = tg.last(OWNER)
        assert "Ins Shop: your week" in summary
        assert "2 orders, 1,160.00 ETB (+190%)" in summary and "the week before: 1 orders" in summary  # not the cancelled one
        assert "Olive soap × 3" in summary and "Honey jar × 2" in summary
        assert "Most viewed" in summary and "Honey jar: 3" in summary
        assert await run(insights.weekly_summaries) == 0  # once a week
        async with session_factory() as s:
            assert (await s.get(Product, honey_id)).views_at_summary == 3  # next week counts from here

        # ---- export: a CSV file in the chat (chat button and dashboard)
        await tg.say(HELPER, "🏪 Sell / My shop")
        await tg.press(HELPER, "ትዕዛዞችን አውጣ")
        doc = tg.last_call(HELPER, "SendDocument")
        assert doc["document"].filename.startswith("ins-orders-") and doc["document"].filename.endswith(".csv")
        text = doc["document"].data.decode("utf-8")
        assert text.startswith("\ufeff")
        rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))
        assert rows[0][:4] == ["date_utc", "order", "status", "payment"]
        assert {r[1] for r in rows[1:]} == {"M-1", "M-2", "M-3"}  # order lines (the cancelled one had none)
        honey_row = next(r for r in rows[1:] if r[1] == "M-1")
        assert honey_row[9:14] == ["Honey jar", "", "2", "400.00", "800.00"]
        st, d = await call("POST", "/api/seller/export", OWNER, {})
        assert st == 200 and d["lines"] == 3 and tg.last_call(OWNER, "SendDocument")
        assert (await call("POST", "/api/seller/export", BUYER, {}))[1]["error"] == "not_a_seller"
    finally:
        await client.close()
        await engine.dispose()
