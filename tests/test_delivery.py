"""Delivery: fees by distance for buyers with a pin (zones for those without), too far refused; the courier link
(a page without login) that marks an order delivered and then stops working."""

import asyncio
import os

import pytest
from aiohttp.test_utils import TestClient, TestServer

from tests.test_webapp import make_init_data

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
OWNER, BUYER, B2 = 9301, 9302, 9303
BOLE = (8.9806, 38.7578)  # the shop
PIASSA = (9.0346, 38.7524)  # 6.0x km north: 7 started km
ADAMA = (8.5400, 39.2700)  # ~75 km away


def test_distance_math():
    from app.services.distance import km_between

    assert 6.0 < km_between(*BOLE, *PIASSA) < 6.1
    assert 70 < km_between(*BOLE, *ADAMA) < 80


def test_delivery(monkeypatch):
    asyncio.run(_run(monkeypatch))


async def _run(monkeypatch):
    from sqlalchemy import select

    from app.bot import server
    from app.bot.main import prepare_database
    from app.core.config import settings
    from app.core.db import engine, session_factory
    from app.models import DeliveryZone, Order, Shop, User
    from tests.factories import make_product, reset_database
    from tests.harness import Tg

    monkeypatch.setattr(settings, "webhook_base_url", "https://shop.example")
    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        owner = User(telegram_id=OWNER, name="Owner", language="en")
        s.add(owner)
        await s.flush()
        shop = Shop(owner_id=owner.id, slug="dl", name="Deliver Shop", phone="+251911223344", city="A", status="active")
        s.add(shop)
        await s.flush()
        rug = make_product(shop_id=shop.id, title="Rug", price=2000, stock=10)
        s.add_all([rug, DeliveryZone(shop_id=shop.id, name="Kazanchis", fee=100)])
        await s.commit()
        shop_id, rug_id, rug_vid = shop.id, rug.id, rug.variants[0].id

    tg = Tg()
    app = server.create_app(tg.bot, tg.dp, secret="s" * 20, path="/webhook/" + "s" * 20)
    client = TestClient(TestServer(app))
    await client.start_server()

    async def call(method, path, uid, body=None):
        r = await client.request(method, path, json=body, headers={"X-Telegram-Init-Data": make_init_data(uid)})
        return r.status, await r.json()

    try:
        # ---- the owner sets up distance pricing (pin from the chat, fees in the dashboard)
        await tg.say(OWNER, "🏪 Sell / My shop")
        await tg.press(OWNER, "Delivery zones")
        await tg.press(OWNER, "Set my shop's location")
        await tg.location(OWNER, *BOLE)
        assert "Shop location saved" in tg.texts(OWNER)[-2] and "Set a fee per km" in tg.last(OWNER)
        for bad, err in (({"km_fee": -1}, "km_fee"), ({"km_max": 0}, "km_max"), ({"pickup": {"lat": 99, "lng": 1}}, "pickup")):
            assert (await call("PATCH", "/api/seller/shop", OWNER, bad))[1]["error"] == err
        st, d = await call("PATCH", "/api/seller/shop", OWNER, {"km_base_fee": 50, "km_fee": 20, "km_max": 30})
        assert d["shop"]["pickup"] == {"lat": BOLE[0], "lng": BOLE[1]} and d["shop"]["km_fee"] == 20.0
        assert (await call("GET", f"/api/shops/{shop_id}", BUYER))[1]["by_distance"] is True

        # ---- app: a pin is priced by distance (7 started km: 50 + 7 x 20 = 190), no zone needed
        st, q = await call("GET", f"/api/shops/{shop_id}/delivery-quote?lat={PIASSA[0]}&lng={PIASSA[1]}", BUYER)
        assert (st, q) == (200, {"km": 7, "fee": 190.0})
        st, q = await call("GET", f"/api/shops/{shop_id}/delivery-quote?lat={ADAMA[0]}&lng={ADAMA[1]}", BUYER)
        assert (st, q["error"], q["max_km"]) == (409, "too_far", 30)
        body = {"shop_id": shop_id, "items": [{"variant_id": rug_vid, "qty": 1}], "phone": "0922334455",
                "address": "Piassa", "method": "cod", "lat": PIASSA[0], "lng": PIASSA[1]}
        st, d = await call("POST", "/api/checkout", BUYER, body)
        assert st == 200 and d["order"]["total"] == 2000 + 190
        st, d = await call("POST", "/api/checkout", BUYER, {**body, "lat": ADAMA[0], "lng": ADAMA[1]})
        assert (st, d["error"]) == (409, "too_far")
        no_pin = {k: v for k, v in body.items() if k not in ("lat", "lng")}
        assert (await call("POST", "/api/checkout", BUYER, no_pin))[1]["error"] == "zone"  # no pin: a zone is needed
        zid = (await call("GET", f"/api/shops/{shop_id}", BUYER))[1]["zones"][0]["id"]
        assert (await call("POST", "/api/checkout", BUYER, {**no_pin, "zone_id": zid}))[1]["order"]["total"] == 2100
        async with session_factory() as s:
            first = await s.scalar(select(Order).order_by(Order.id))
            assert (first.delivery_zone, first.delivery_fee) == ("7 km", 190)

        # ---- chat: with a pin the zone question is skipped; too far is explained
        await tg.say(B2, f"/start p_{rug_id}")
        await tg.press(B2, "English")
        await tg.press(B2, "Add to cart")
        await tg.say(B2, "🛒 Cart")
        await tg.press(B2, "Checkout")
        await tg.say(B2, "0922334455")
        await tg.location(B2, *ADAMA)
        await tg.say(B2, "Adama, near the station")
        assert "up to 30 km" in tg.last(B2) and tg.find_button(B2, "Change address")
        await tg.press(B2, "Change address")
        await tg.location(B2, *PIASSA)
        await tg.say(B2, "Piassa, Hotel Ethiopia")
        confirm = tg.last(B2)
        assert "Delivery, 7 km — 190.00 ETB" in confirm and "2,190.00 ETB" in confirm and "Kazanchis" not in confirm
        await tg.press(B2, "Cash on delivery")

        # ---- the courier link: only for orders being worked on
        async with session_factory() as s:
            o = (await s.scalars(select(Order).order_by(Order.id.desc()))).first()
            order_id, code = o.id, o.code
        assert (await call("POST", f"/api/seller/orders/{order_id}/courier", OWNER))[1]["error"] == "bad_state"  # placed
        await tg.press(OWNER, "Accept")
        await tg.press(OWNER, "Courier link")
        url = tg.last(OWNER).split("\n")[-1]
        assert url.startswith("https://shop.example/c/")
        token = url.rsplit("/", 1)[1]
        st, d = await call("POST", f"/api/seller/orders/{order_id}/courier", OWNER)
        assert d["url"] == url  # the same link from the dashboard

        r = await client.get(f"/c/{token}")  # no login needed
        page = await r.text()
        assert r.status == 200 and "Deliver Shop" in page and "Piassa, Hotel Ethiopia" in page
        assert "Collect 2,190.00 ETB in cash" in page and "tel:+251922334455" in page and "google.com/maps?q=" in page
        assert "Rug × 1" in page
        assert (await client.get("/c/not-a-real-token")).status == 404
        r = await client.post(f"/c/{token}")
        assert r.status == 200 and f"Order {code} is marked delivered" in await r.text()
        async with session_factory() as s:
            o = await s.get(Order, order_id)
            assert (o.status, o.payment_status, o.courier_token) == ("handed_over", "unpaid", None)
        assert "Did you receive it?" in tg.last(B2)  # the buyer is asked to confirm
        await tg.press(B2, "I received it")
        async with session_factory() as s:
            o = await s.get(Order, order_id)
            assert (o.status, o.payment_status) == ("delivered", "paid")
        assert tg.find_button(B2, "5⭐")  # asked to rate
        assert any(code in x and "Delivered" in x for x in tg.texts(OWNER))
        assert (await client.get(f"/c/{token}")).status == 404  # the link stops working
        assert (await client.post(f"/c/{token}")).status == 404
    finally:
        await client.close()
        await engine.dispose()
