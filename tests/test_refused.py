"""Refused cash-on-delivery orders: the seller (chat or dashboard) or the courier marks a shipped order as refused.
The stock and the discount code's use come back, and the buyer must pay first in that shop, and only that shop,
until the seller allows cash on delivery again."""

import asyncio
import os

import pytest
from aiohttp.test_utils import TestClient, TestServer

from tests.test_webapp import make_init_data

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
OWNER, BUYER, OTHER_OWNER, BUYER2 = 9401, 9402, 9403, 9404  # BUYER2: checkout allows a few orders a minute


def test_refused(monkeypatch):
    asyncio.run(_run(monkeypatch))


async def _run(monkeypatch):
    from sqlalchemy import select

    from app.bot import server
    from app.bot.main import prepare_database
    from app.core.config import settings
    from app.core.db import engine, session_factory
    from app.models import CodBlock, Order, ProductVariant, Shop, ShopPaymentAccount, User
    from tests.factories import make_product, reset_database
    from tests.harness import Tg

    monkeypatch.setattr(settings, "webhook_base_url", "https://shop.example")
    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        owner, other = User(telegram_id=OWNER, name="Owner", language="en"), User(telegram_id=OTHER_OWNER, name="O2", language="en")
        s.add_all([owner, other])
        await s.flush()
        shop = Shop(owner_id=owner.id, slug="rf", name="Refuse Shop", phone="+251911223344", city="A", status="active")
        shop2 = Shop(owner_id=other.id, slug="rf2", name="Other Shop", phone="+251911223355", city="A", status="active")
        s.add_all([shop, shop2])
        await s.flush()
        lamp, cup = make_product(shop_id=shop.id, title="Lamp", price=500, stock=5), make_product(shop_id=shop2.id, title="Cup", price=50, stock=5)
        s.add_all([lamp, cup, ShopPaymentAccount(shop_id=shop.id, provider="telebirr", account_number="0911223344", holder_name="Owner")])
        await s.commit()
        shop_id, shop2_id, lamp_vid, cup_vid = shop.id, shop2.id, lamp.variants[0].id, cup.variants[0].id

    tg = Tg()
    app = server.create_app(tg.bot, tg.dp, secret="s" * 20, path="/webhook/" + "s" * 20)
    client = TestClient(TestServer(app))
    await client.start_server()

    async def call(method, path, uid, body=None):
        r = await client.request(method, path, json=body, headers={"X-Telegram-Init-Data": make_init_data(uid)})
        return r.status, await r.json()

    def order_body(method="cod", vid=lamp_vid, sid=shop_id):
        return {"shop_id": sid, "items": [{"variant_id": vid, "qty": 2}], "phone": "0922334455", "address": "Bole", "method": method}

    async def stock():
        async with session_factory() as s:
            return (await s.get(ProductVariant, lamp_vid)).stock

    try:
        # ---- order 1 (app, cash on delivery): the seller ships it from the chat, then the buyer refuses it
        st, d = await call("POST", "/api/checkout", BUYER, order_body())
        assert st == 200 and await stock() == 3
        oid = d["order"]["id"]
        await tg.press(OWNER, "Accept")
        assert not tg.find_button(OWNER, "Buyer refused it")  # only once it's out for delivery
        await tg.press(OWNER, "Packed")
        await tg.press(OWNER, "Shipped")
        await tg.press(OWNER, "Buyer refused it")
        assert "will have to pay first" in tg.last(OWNER)
        await tg.press(OWNER, "Yes, the buyer refused it")
        assert "Refused at delivery" in tg.texts(OWNER)[-1] or any("Refused at delivery" in x for x in tg.texts(OWNER)[-3:])
        assert any("asks you to pay before delivery" in x for x in tg.texts(BUYER))
        assert await stock() == 5  # the courier brings it back
        async with session_factory() as s:
            assert (await s.get(Order, oid)).status == "refused"
            assert await s.scalar(select(CodBlock.id).where(CodBlock.shop_id == shop_id))

        # ---- now this buyer must pay first here: the app hides cash on delivery and the server refuses it
        st, d = await call("GET", f"/api/shops/{shop_id}", BUYER)
        assert d["methods"]["cod"] is False and d["methods"]["cod_blocked"] is True
        st, d = await call("POST", "/api/checkout", BUYER, order_body())
        assert (st, d["error"]) == (409, "cod_blocked") and await stock() == 5
        # ... and in the chat: no cash-on-delivery button, with the reason
        await tg.say(BUYER, "/start shop_rf")
        await tg.press(BUYER, "English")
        await tg.press(BUYER, "All products")
        await tg.press(BUYER, "Add to cart")
        await tg.say(BUYER, "🛒 Cart")
        await tg.press(BUYER, "Checkout")
        await tg.press(BUYER, "Bole")  # the address saved by the app orders
        assert "asks you to pay before delivery" in tg.last(BUYER)
        assert not tg.find_button(BUYER, "Cash on delivery") and tg.find_button(BUYER, "···3344")
        await tg.press(BUYER, "Cancel")
        # ... but only in this shop
        assert (await call("GET", f"/api/shops/{shop2_id}", BUYER))[1]["methods"]["cod"] is True
        st, d = await call("POST", "/api/checkout", BUYER, order_body(vid=cup_vid, sid=shop2_id))
        assert st == 200
        # another shop's owner can't lift it
        assert (await call("POST", f"/api/seller/orders/{oid}/allow-cod", OTHER_OWNER))[0] == 404

        # ---- the seller allows cash on delivery again from the dashboard
        st, d = await call("POST", f"/api/seller/orders/{oid}/allow-cod", OWNER)
        assert d == {"ok": True, "lifted": True}
        assert (await call("POST", f"/api/seller/orders/{oid}/allow-cod", OWNER))[1]["lifted"] is False
        st, d = await call("POST", "/api/checkout", BUYER, order_body())
        assert st == 200
        oid2 = d["order"]["id"]

        # ---- order 2: refused through the dashboard (only once shipped)
        assert (await call("POST", f"/api/seller/orders/{oid2}/refused", OWNER))[1]["error"] == "bad_state"
        for s_ in ("accepted", "packed", "shipped"):
            await call("POST", f"/api/seller/orders/{oid2}/status", OWNER, {"status": s_})
        st, d = await call("GET", "/api/seller/orders?filter=shipped", OWNER)
        assert d["orders"][0]["can_refuse"] is True
        st, d = await call("POST", f"/api/seller/orders/{oid2}/refused", OWNER)
        assert d["order"]["status"] == "refused" and await stock() == 5
        st, d = await call("GET", "/api/seller/orders?filter=done", OWNER)
        assert oid2 in [o["id"] for o in d["orders"]]
        await call("POST", f"/api/seller/orders/{oid2}/allow-cod", OWNER)

        # ---- order 3: the courier marks it refused on the courier page
        st, d = await call("POST", "/api/checkout", BUYER, order_body())
        oid3 = d["order"]["id"]
        await call("POST", f"/api/seller/orders/{oid3}/status", OWNER, {"status": "accepted"})
        url = (await call("POST", f"/api/seller/orders/{oid3}/courier", OWNER))[1]["url"]
        token = url.rsplit("/", 1)[1]
        page = await (await client.get(f"/c/{token}")).text()
        assert "Buyer refused / no answer" in page and f'action="/c/{token}/refused"' in page
        r = await client.post(f"/c/{token}/refused")
        assert r.status == 200 and "marked as refused" in await r.text()
        assert any("courier marked order" in x for x in tg.texts(OWNER))
        assert (await client.get(f"/c/{token}")).status == 404  # the link stops working
        assert await stock() == 5
        async with session_factory() as s:  # the courier's refusal blocks cash on delivery too
            assert await s.scalar(select(CodBlock.order_id).where(CodBlock.shop_id == shop_id)) == oid3

        # ---- a paid order can't be refused
        async with session_factory() as s:
            acc = await s.scalar(select(ShopPaymentAccount.id))
        st, d = await call("POST", "/api/checkout", BUYER2, order_body(method=acc))
        assert st == 200, d
        async with session_factory() as s:
            o = await s.get(Order, d["order"]["id"])
            o.status, o.payment_status = "shipped", "paid"
            await s.commit()
        assert (await call("POST", f"/api/seller/orders/{o.id}/refused", OWNER))[1]["error"] == "bad_state"

        # ---- cash on delivery switched off by the shop is refused by the server too (not only hidden)
        async with session_factory() as s:
            await s.execute(CodBlock.__table__.delete())
            (await s.get(Shop, shop_id)).accept_cod = False
            await s.commit()
        st, d = await call("POST", "/api/checkout", BUYER2, order_body())
        assert (st, d["error"]) == (400, "method")
    finally:
        await client.close()
        await engine.dispose()
