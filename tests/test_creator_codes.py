"""Creator codes: a discount code with a creator's name and commission. Delivered orders that used it count as the
creator's sales; the shop records payments; the creator's own page /k/<token> shows the same numbers."""

import asyncio
import os

import pytest
from aiohttp.test_utils import TestClient, TestServer

from tests.test_webapp import make_init_data

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
OWNER, B1, B2 = 9701, 9702, 9703


def test_creator_codes(monkeypatch):
    asyncio.run(_run(monkeypatch))


async def _run(monkeypatch):
    from app.bot import server
    from app.bot.main import prepare_database
    from app.core.config import settings
    from app.core.db import engine, session_factory
    from app.models import Shop, User
    from tests.factories import make_product, on_plan, reset_database
    from tests.harness import Tg

    monkeypatch.setattr(settings, "webhook_base_url", "https://shop.example")
    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        owner = User(telegram_id=OWNER, name="Owner", language="en")
        s.add(owner)
        await s.flush()
        shop = on_plan(Shop(owner_id=owner.id, slug="cc", name="Creator Shop", phone="+251911223344", city="A", status="active"), "basic")
        s.add(shop)
        await s.flush()
        hat = make_product(shop_id=shop.id, title="Hat", price=1000, stock=10)
        s.add(hat)
        await s.commit()
        shop_id, hat_vid = shop.id, hat.variants[0].id

    tg = Tg()
    app = server.create_app(tg.bot, tg.dp, secret="s" * 20, path="/webhook/" + "s" * 20)
    client = TestClient(TestServer(app))
    await client.start_server()

    async def call(method, path, uid, body=None):
        r = await client.request(method, path, json=body, headers={"X-Telegram-Init-Data": make_init_data(uid)})
        return r.status, await r.json()

    async def code():
        return (await call("GET", "/api/seller/settings", OWNER))[1]["discount_codes"][0]

    async def order(uid):
        body = {"shop_id": shop_id, "items": [{"variant_id": hat_vid, "qty": 1}], "phone": "0922334455",
                "address": "Bole", "method": "cod", "discount_code": "sara10"}
        oid = (await call("POST", "/api/checkout", uid, body))[1]["order"]["id"]
        for s_ in ("accepted", "packed", "shipped"):
            await call("POST", f"/api/seller/orders/{oid}/status", OWNER, {"status": s_})
        return oid

    try:
        base = {"code": "SARA10", "kind": "percent", "value": 10}
        assert (await call("POST", "/api/seller/codes", OWNER, {**base, "commission": 5}))[1]["error"] == "code_commission"
        assert (await call("POST", "/api/seller/codes", OWNER, {**base, "partner": "Sara", "commission": 60}))[1]["error"] == "code_commission"
        assert (await call("POST", "/api/seller/codes", OWNER, {**base, "partner": "S" * 61}))[1]["error"] == "code_partner"
        st, d = await call("POST", "/api/seller/codes", OWNER, {**base, "partner": "Sara", "commission": 5})
        assert st == 200
        c = await code()
        assert c["partner"] == "Sara" and c["commission_percent"] == 5.0 and c["stats"]["orders"] == 0
        assert c["partner_url"].startswith("https://shop.example/k/")
        token = c["partner_url"].rsplit("/", 1)[1]

        # ---- two orders with the code: one delivered, one on its way
        o1 = await order(B1)
        await order(B2)
        await call("POST", f"/api/orders/{o1}/received", B1)
        c = await code()
        assert c["stats"] == {"orders": 1, "pending": 1, "sales": 900.0, "earned": 45.0, "paid": 0.0, "owed": 45.0}

        # ---- the creator's page shows the same numbers, without a login
        r = await client.get(f"/k/{token}")
        page = await r.text()
        assert r.status == 200 and "Creator Shop" in page and "SARA10" in page and "Discount code for Sara" in page
        assert "900.00 ETB" in page and "45.00 ETB" in page and "Orders on their way" in page
        assert (await client.get("/k/nope")).status == 404

        # ---- the shop pays, then the second order arrives
        st, d = await call("POST", f"/api/seller/codes/{c['id']}/paid", OWNER)
        assert d["discount_codes"][0]["stats"]["owed"] == 0
        async with session_factory() as s:
            from sqlalchemy import select

            from app.models import Order
            o2 = (await s.scalars(select(Order).where(Order.status == "shipped"))).one()
            o2_id = o2.id
        await call("POST", f"/api/orders/{o2_id}/received", B2)
        c = await code()
        assert (c["stats"]["earned"], c["stats"]["paid"], c["stats"]["owed"]) == (90.0, 45.0, 45.0)
        assert (await call("POST", f"/api/seller/codes/{c['id']}/paid", B1))[0] == 403  # not the owner

        # ---- the chat's code list shows the creator's numbers
        await tg.say(OWNER, "🏪 Sell / My shop")
        await tg.press(OWNER, "Discount codes")
        assert "👤 Sara · SARA10: 2 orders delivered, 1,800.00 ETB sales, owed 45.00 ETB" in tg.last(OWNER)
    finally:
        await client.close()
        await engine.dispose()
