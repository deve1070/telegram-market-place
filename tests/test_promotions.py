"""Promotions: sale prices (old price crossed out), discount codes (percent/fixed, minimum, use limit, expiry, owner
only), free delivery above an amount; applied the same way in the chat checkout and the Mini App checkout."""

import asyncio
import os
from datetime import timedelta

import pytest
from aiohttp.test_utils import TestClient, TestServer

from tests.test_webapp import make_init_data

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
OWNER, HELPER, B1, B2, B3 = 9001, 9002, 9003, 9004, 9005


def test_promotions():
    asyncio.run(_run())


async def _run():
    from sqlalchemy import select

    from app.bot import server
    from app.bot.main import prepare_database
    from app.core.db import engine, session_factory
    from app.models import DeliveryZone, DiscountCode, Order, Product, Shop, ShopMember, User
    from app.services import discounts
    from tests.factories import make_product, on_plan, reset_database
    from tests.harness import Tg

    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        owner = User(telegram_id=OWNER, name="Owner", language="en")
        helper = User(telegram_id=HELPER, name="Helper", language="en")
        s.add_all([owner, helper])
        await s.flush()
        shop = Shop(owner_id=owner.id, slug="promo", name="Promo Shop", phone="+251911223344", city="A",
                    status="active")
        s.add(on_plan(shop))  # the features under test are in the paid plans
        await s.flush()
        s.add(ShopMember(shop_id=shop.id, user_id=helper.id, role="staff"))
        dress = make_product(shop_id=shop.id, category_id=1, title="Dress", price=1000, stock=50)
        s.add_all([dress, DeliveryZone(shop_id=shop.id, name="Bole", fee=80)])
        await s.commit()
        shop_id, dress_id = shop.id, dress.id
        dress_vid = dress.variants[0].id

    tg = Tg()
    app = server.create_app(tg.bot, tg.dp, secret="s" * 20, path="/webhook/" + "s" * 20)
    client = TestClient(TestServer(app))
    await client.start_server()

    async def call(method, path, uid, body=None):
        r = await client.request(method, path, json=body, headers={"X-Telegram-Init-Data": make_init_data(uid)})
        return r.status, await r.json()

    st, shop_view = await call("GET", f"/api/shops/{shop_id}", B1)
    assert st == 200, shop_view
    zone_id = shop_view["zones"][0]["id"]

    def order_body(qty=1, code=None):
        return {"shop_id": shop_id, "items": [{"variant_id": dress_vid, "qty": qty}], "phone": "0922334455",
                "address": "Bole", "method": "cod", "zone_id": zone_id, "discount_code": code}

    try:
        # ---- sale price: the old price must be above the price; buyers see it crossed out
        row = {"values": {}, "price": 800, "stock": 50, "compare_at": 800}
        st, d = await call("PATCH", f"/api/seller/products/{dress_id}", OWNER, {"options": [], "variants": [row]})
        assert (st, d["error"]) == (400, "compare_at")
        row["compare_at"] = 1000
        st, d = await call("PATCH", f"/api/seller/products/{dress_id}", HELPER, {"options": [], "variants": [row]})
        assert st == 200, d  # staff may change prices
        p = (await call("GET", f"/api/products/{dress_id}", B1))[1]["product"]
        assert (p["price"], p["compare_at"], p["variants"][0]["compare_at"]) == (800.0, 1000.0, 1000.0)
        await tg.say(B1, f"/start p_{dress_id}")
        await tg.press(B1, "English")
        assert "<s>1,000.00 ETB</s> 800.00 ETB" in tg.last(B1)

        # ---- codes: owner only, validated
        bad = [({"code": "ab", "kind": "percent", "value": 10}, "code_code"),
               ({"code": "BIG", "kind": "percent", "value": 95}, "code_value"),
               ({"code": "X1Y", "kind": "other", "value": 5}, "code_kind")]
        for body, err in bad:
            assert (await call("POST", "/api/seller/codes", OWNER, body))[1]["error"] == err
        assert (await call("POST", "/api/seller/codes", HELPER, {"code": "NOPE", "kind": "percent", "value": 5}))[1]["error"] == "owner_only"
        st, d = await call("POST", "/api/seller/codes", OWNER, {"code": "eid10", "kind": "percent", "value": 10})
        assert st == 200 and d["discount_codes"][0]["code"] == "EID10"
        await call("POST", "/api/seller/codes", OWNER, {"code": "ONCE", "kind": "fixed", "value": 100,
                                                        "min_subtotal": 1500, "max_uses": 1})
        assert (await call("POST", "/api/seller/codes", OWNER, {"code": "EID10", "kind": "fixed", "value": 5}))[1]["error"] == "code_taken"

        # ---- the app's preview, then the order: 10% off 2 x 800 = -160; delivery 80
        st, d = await call("GET", f"/api/shops/{shop_id}/price?qty=1&code=Eid10&subtotal=1600", B1)
        assert (st, d) == (200, {"deal_percent": None, "deal": 0.0, "code": "EID10", "discount": 160.0})
        assert (await call("GET", f"/api/shops/{shop_id}/price?qty=1&code=NOPE&subtotal=1600", B1))[1]["error"] == "code_unknown"
        st, d = await call("GET", f"/api/shops/{shop_id}/price?qty=1&code=ONCE&subtotal=800", B1)
        assert (st, d["error"], d["minimum"]) == (409, "code_min", 1500.0)
        st, d = await call("POST", "/api/checkout", B1, order_body(2, "eid10"))
        assert st == 200 and d["order"]["total"] == 1600 - 160 + 80

        # ---- the last use of a limited code, claimed by two buyers at the same moment: only one gets it
        (s1, d1), (s2, d2) = await asyncio.gather(
            call("POST", "/api/checkout", B2, order_body(2, "ONCE")),
            call("POST", "/api/checkout", B3, order_body(2, "ONCE")),
        )
        assert sorted([s1, s2]) == [200, 409] and "code_used_up" in (d1.get("error"), d2.get("error"))
        winner = d1 if s1 == 200 else d2
        assert winner["order"]["total"] == 1600 - 100 + 80
        # the seller cancelling that (cash) order gives the use back
        st, d = await call("POST", f"/api/seller/orders/{winner['order']['id']}/status", HELPER, {"status": "cancelled"})
        assert st == 200, d
        async with session_factory() as s:
            assert (await s.scalar(select(DiscountCode).where(DiscountCode.code == "ONCE"))).used == 0
        # expired and paused codes are refused
        async with session_factory() as s:
            once = await s.scalar(select(DiscountCode).where(DiscountCode.code == "ONCE"))
            once.expires_at = discounts.utcnow() - timedelta(minutes=1)
            await s.commit()
        assert (await call("POST", "/api/checkout", B2, order_body(2, "ONCE")))[1]["error"] == "code_expired"
        eid_id = next(c["id"] for c in (await call("GET", "/api/seller/settings", OWNER))[1]["discount_codes"] if c["code"] == "EID10")
        await call("POST", f"/api/seller/codes/{eid_id}/toggle", OWNER, {})
        assert (await call("POST", "/api/checkout", B2, order_body(1, "EID10")))[1]["error"] == "code_unknown"
        await call("POST", f"/api/seller/codes/{eid_id}/toggle", OWNER, {})

        # ---- free delivery above an amount (after the discount)
        st, d = await call("PATCH", "/api/seller/shop", OWNER, {"free_delivery_over": 1500})
        assert d["shop"]["free_delivery_over"] == 1500.0
        assert (await call("GET", f"/api/shops/{shop_id}", B1))[1]["free_delivery_over"] == 1500.0
        st, d = await call("POST", "/api/checkout", B2, order_body(2))  # 1600 >= 1500: free
        assert d["order"]["total"] == 1600
        st, d = await call("POST", "/api/checkout", B2, order_body(2, "EID10"))  # 1440 after discount: fee again
        assert d["order"]["total"] == 1440 + 80

        # ---- chat checkout with a code; the seller's notice shows it
        await call("PATCH", "/api/seller/shop", OWNER, {"free_delivery_over": None})
        await tg.press(B1, "Add to cart")
        await tg.say(B1, "🛒 Cart")
        await tg.press(B1, "Checkout")
        await tg.say(B1, "0922334455")
        await tg.press(B1, "Bole")  # saved address from the app order
        await tg.press(B1, "Bole —")  # delivery zone
        await tg.press(B1, "Discount code")
        await tg.say(B1, "wrong")
        assert "isn't valid" in tg.texts(B1)[-2]
        await tg.press(B1, "Discount code")
        await tg.say(B1, "eid10")
        assert "Code applied: −80.00 ETB" in tg.texts(B1)[-2]
        confirm = tg.last(B1)
        assert "Discount EID10: −80.00 ETB" in confirm and "800.00 ETB" in confirm  # 800 - 80 + 80
        await tg.press(B1, "Cash on delivery")
        assert any("Discount EID10" in x for x in tg.texts(OWNER))
        async with session_factory() as s:
            last = (await s.scalars(select(Order).order_by(Order.id.desc()))).first()
            assert (last.discount, last.discount_code, last.total) == (80, "EID10", 800)

        # ---- the owner's chat menu: create and pause codes
        await tg.say(OWNER, "🏪 Sell / My shop")
        await tg.press(OWNER, "Discount codes")
        await tg.press(OWNER, "New code")
        await tg.say(OWNER, "nonsense")
        assert "Send the code and the discount" in tg.last(OWNER)
        await tg.say(OWNER, "WELCOME 100")
        assert "WELCOME</b> is ready" in tg.texts(OWNER)[-2]
        await tg.press(OWNER, "WELCOME −100.00 ETB")
        assert "Switched off" in tg.alerts()[-1]
        async with session_factory() as s:
            w = await s.scalar(select(DiscountCode).where(DiscountCode.code == "WELCOME"))
            assert (w.kind, w.value, w.active) == ("fixed", 100, False)
        await tg.say(HELPER, "🏪 Sell / My shop")
        assert "Discount codes" not in str(tg.last_markup(HELPER))
    finally:
        await client.close()
        await engine.dispose()
