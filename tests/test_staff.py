"""Shop members: the owner invites a helper with a one-time link; staff work orders, products and payment
confirmations but can't touch money, plan, staff or shop settings; shop notifications reach every member."""

import asyncio
import os

import pytest
from aiohttp.test_utils import TestClient, TestServer

from tests.test_webapp import make_init_data

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
OWNER, HELPER, OTHER, BUYER = 5001, 5002, 5003, 5004


def test_staff():
    asyncio.run(_run())


async def _run():
    from datetime import timedelta

    from sqlalchemy import select

    from app.bot import server
    from app.bot.main import prepare_database
    from app.core.db import engine, session_factory
    from app.models import Shop, ShopMember, ShopPaymentAccount, StaffInvite, User
    from app.services.members import utcnow
    from tests.factories import make_product, on_plan, reset_database
    from tests.harness import Tg

    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        owner = User(telegram_id=OWNER, name="Owner", language="en")
        other = User(telegram_id=OTHER, name="Other", language="en")
        s.add_all([owner, other])
        await s.flush()
        shop = Shop(owner_id=owner.id, slug="team", name="Team Shop", phone="+251911223344", city="Addis",
                    status="active")
        s.add(on_plan(shop))  # the features under test are in the paid plans
        await s.flush()
        s.add_all([
            make_product(shop_id=shop.id, category_id=1, title="Kettle", price=900, stock=5),
            ShopPaymentAccount(shop_id=shop.id, provider="telebirr", account_number="251911223344",
                               holder_name="Owner Name"),
        ])
        other_shop = Shop(owner_id=other.id, slug="else", name="Else", phone="+251911223355", city="Addis",
                          status="active")
        s.add(other_shop)
        await s.commit()
        shop_id = shop.id

    tg = Tg()
    app = server.create_app(tg.bot, tg.dp, secret="s" * 20, path="/webhook/" + "s" * 20)
    client = TestClient(TestServer(app))
    await client.start_server()

    async def call(method, path, uid, body=None):
        r = await client.request(method, path, json=body, headers={"X-Telegram-Init-Data": make_init_data(uid)})
        return r.status, (await r.json() if r.content_type == "application/json" else None)

    try:
        # ---- the owner's chat menu has Staff; the owner invites a helper
        await tg.say(OWNER, "/start")
        await tg.say(OWNER, "🏪 Sell / My shop")
        assert tg.find_button(OWNER, "👥 Staff") and tg.find_button(OWNER, "💳 Payment accounts")
        await tg.press(OWNER, "Staff")
        assert "Owner" in tg.last(OWNER)
        await tg.press(OWNER, "Invite a helper")
        link = tg.last(OWNER).split("\n")[-1]
        assert link.startswith("https://t.me/testbot?start=staff_")
        token = link.split("staff_")[1]

        # ---- the helper opens the link: joins, and the owner is told
        await tg.say(HELPER, f"/start staff_{token}", name="Helper")
        await tg.press(HELPER, "English")
        assert "You now help run Team Shop" in tg.last(HELPER)
        assert "Helper joined Team Shop" in tg.last(OWNER)
        # the link works once; someone who already has a shop can't join; an old link has expired
        await tg.say(OTHER, f"/start staff_{token}")
        assert "already used" in tg.last(OTHER)
        async with session_factory() as s:
            inv2 = StaffInvite(token="t" * 16, shop_id=shop_id, expires_at=utcnow() + timedelta(hours=1))
            inv3 = StaffInvite(token="e" * 16, shop_id=shop_id, expires_at=utcnow() - timedelta(minutes=1))
            s.add_all([inv2, inv3])
            await s.commit()
        await tg.say(OTHER, "/start staff_" + "t" * 16)
        assert "already belong to a shop" in tg.last(OTHER)
        await tg.say(OTHER, "/start staff_" + "e" * 16)
        assert "expired" in tg.last(OTHER)
        await tg.say(OTHER, "/start staff_nonsense")
        assert "not valid" in tg.last(OTHER)

        # ---- the helper's menu: orders and products, no money/plan/staff/settings
        await tg.say(HELPER, "🏪 Sell / My shop")
        menu = str(tg.last_markup(HELPER))
        assert "help run this shop" in tg.last(HELPER)
        assert "Add product" in menu and "Orders" in menu and "Leave this shop" in menu
        for owner_thing in ("💳 Payment accounts", "🚚 Delivery zones", "💎 My plan", "✔️ Get verified", "👥 Staff"):
            assert owner_thing not in menu, owner_thing
        for data in ("s:pay", "s:zones", "s:plan", "s:verify", "s:staff", "stinv"):  # old buttons can't reach them
            n = len(tg.texts(HELPER))
            await tg.click(HELPER, data)
            assert len(tg.texts(HELPER)) == n, data  # nothing was shown

        # ---- shop notifications reach both: a buyer's cash order
        await tg.say(BUYER, "/start shop_team")
        await tg.press(BUYER, "English")
        await tg.press(BUYER, "All products")
        await tg.press(BUYER, "Add to cart")
        await tg.say(BUYER, "🛒 Cart")
        await tg.press(BUYER, "Checkout")
        await tg.say(BUYER, "0922334455")
        await tg.say(BUYER, "✍️ Skip, I'll type my address")
        await tg.say(BUYER, "Bole")
        await tg.press(BUYER, "Cash on delivery")
        assert any("New order" in x for x in tg.texts(OWNER)) and any("New order" in x for x in tg.texts(HELPER))
        # the helper can accept it
        await tg.press(HELPER, "Accept")
        assert "Accepted" in tg.last(HELPER)

        # ---- dashboard API: the helper works products and orders, not settings
        st, me = await call("GET", "/api/me", HELPER)
        assert me["is_seller"] is True and me["seller_role"] == "staff"
        assert (await call("GET", "/api/me", OWNER))[1]["seller_role"] == "owner"
        assert (await call("GET", "/api/seller/products", HELPER))[0] == 200
        assert (await call("GET", "/api/seller/orders", HELPER))[0] == 200
        st, d = await call("GET", "/api/seller/settings", HELPER)
        assert st == 200 and d["role"] == "staff"  # categories for the product editor
        for method, path, body in (
            ("PATCH", "/api/seller/shop", {"city": "Mekelle"}),
            ("POST", "/api/seller/zones", {"name": "Bole", "fee": 10}),
            ("POST", "/api/seller/accounts", {"provider": "telebirr", "number": "0911000000", "holder": "X"}),
            ("POST", "/api/seller/staff/invite", {}),
            ("DELETE", "/api/seller/shop/logo", None),
        ):
            st, d = await call(method, path, HELPER, body)
            assert (st, d["error"]) == (403, "owner_only"), path
        st, d = await call("GET", "/api/seller/settings", OWNER)
        assert [(m["name"], m["role"]) for m in d["staff"]] == [("Owner", "owner"), ("Helper", "staff")]
        st, d = await call("POST", "/api/seller/staff/invite", OWNER, {})
        assert st == 200 and "start=staff_" in d["link"] and d["hours"] == 48

        # ---- the owner removes the helper (the owner can't be removed); the helper is told
        helper_id = next(m["id"] for m in (await call("GET", "/api/seller/settings", OWNER))[1]["staff"] if m["role"] == "staff")
        owner_id = next(m["id"] for m in (await call("GET", "/api/seller/settings", OWNER))[1]["staff"] if m["role"] == "owner")
        assert (await call("DELETE", f"/api/seller/staff/{owner_id}", OWNER))[0] == 404
        await tg.say(OWNER, "🏪 Sell / My shop")
        await tg.press(OWNER, "Staff")
        await tg.press(OWNER, "❌ Helper")
        assert "no longer staff at Team Shop" in tg.last(HELPER)
        assert (await call("GET", "/api/seller/products", HELPER))[1]["error"] == "not_a_seller"
        assert helper_id

        # ---- a helper can also leave on their own
        await tg.press(OWNER, "Invite a helper")
        token2 = tg.last(OWNER).split("staff_")[1]
        await tg.say(HELPER, f"/start staff_{token2}")
        await tg.say(HELPER, "🏪 Sell / My shop")
        await tg.press(HELPER, "Leave this shop")
        assert "You left Team Shop" in tg.last(HELPER) and "Helper left your shop staff" in tg.last(OWNER)
        async with session_factory() as s:
            rows = (await s.scalars(select(ShopMember).where(ShopMember.shop_id == shop_id))).all()
            assert [(r.role) for r in rows] == ["owner"]
    finally:
        await client.close()
        await engine.dispose()
