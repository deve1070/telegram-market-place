"""What each plan includes: helpers, channel posts per day, promotions, insights; referral rewards on a referred
shop's first paid plan; the admin's plan figures and /planfeatures."""

import asyncio
import os
from datetime import timedelta

import pytest
from aiohttp.test_utils import TestClient, TestServer

from tests.test_webapp import make_init_data

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
FREE_OWNER, BASIC_OWNER, H1, H2, NEWBIE, ADMIN = 9501, 9502, 9503, 9504, 9505, 9001
CHANNEL = -1005550001111


def test_plan_features():
    asyncio.run(_run())


async def _run():
    from decimal import Decimal

    from sqlalchemy import select

    from app.bot import server
    from app.bot.main import prepare_database
    from app.core.db import engine, session_factory
    from app.models import ChannelPost, DiscountCode, Shop, SubscriptionInvoice, User
    from app.services import discounts, insights, moderation, plans
    from app.services.entitlements import effective_plan
    from tests.factories import make_product, on_plan, reset_database
    from tests.harness import Tg

    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        free_o = User(telegram_id=FREE_OWNER, name="Free Owner", language="en")
        basic_o = User(telegram_id=BASIC_OWNER, name="Basic Owner", language="en")
        s.add_all([free_o, basic_o])
        await s.flush()
        free = Shop(owner_id=free_o.id, slug="freeshop", name="Free Shop", phone="+251911223344", city="A",
                    status="active")
        basic = on_plan(Shop(owner_id=basic_o.id, slug="basicshop", name="Basic Shop", phone="+251911223355",
                             city="A", status="active"), "basic")
        s.add_all([free, basic])
        await s.flush()
        vase = make_product(shop_id=free.id, title="Vase", price=300, stock=1)
        s.add_all([vase] + [make_product(shop_id=free.id, title=f"Item {i}", price=10, stock=9) for i in range(4)])
        await s.commit()
        free_id, basic_id, vase_id = free.id, basic.id, vase.id

    tg = Tg()
    app = server.create_app(tg.bot, tg.dp, secret="s" * 20, path="/webhook/" + "s" * 20)
    client = TestClient(TestServer(app))
    await client.start_server()

    async def call(method, path, uid, body=None):
        r = await client.request(method, path, json=body, headers={"X-Telegram-Init-Data": make_init_data(uid)})
        return r.status, await r.json()

    try:
        # ---- helpers: Free has none, Basic one
        await tg.say(FREE_OWNER, "🏪 Sell / My shop")
        await tg.press(FREE_OWNER, "Staff")
        await tg.press(FREE_OWNER, "Invite a helper")
        assert "Free plan allows 0 helper" in tg.alerts()[-1]
        assert (await call("POST", "/api/seller/staff/invite", FREE_OWNER, {}))[1]["error"] == "plan_staff"
        st, d = await call("POST", "/api/seller/staff/invite", BASIC_OWNER, {})
        link1 = d["link"]
        st, d = await call("POST", "/api/seller/staff/invite", BASIC_OWNER, {})
        link2 = d["link"]  # made before anyone joined
        await tg.say(H1, "/start staff_" + link1.split("staff_")[1])
        await tg.press(H1, "English")
        assert "You now help run Basic Shop" in tg.last(H1)
        await tg.say(H2, "/start staff_" + link2.split("staff_")[1])
        await tg.press(H2, "English")
        assert "as many helpers as its plan allows" in tg.last(H2)  # the seat is taken
        assert (await call("POST", "/api/seller/staff/invite", BASIC_OWNER, {}))[1]["error"] == "plan_staff"

        # ---- channel posts: Free may post 3 in any 24 hours
        await tg.channel_admin(FREE_OWNER, CHANNEL, "Free Channel")
        products = (await call("GET", "/api/seller/products", FREE_OWNER))[1]["items"]
        for p in products[:3]:
            assert (await call("POST", f"/api/seller/products/{p['id']}/post", FREE_OWNER))[0] == 200
        st, d = await call("POST", f"/api/seller/products/{products[3]['id']}/post", FREE_OWNER)
        assert (st, d["error"], d["limit"]) == (402, "plan_posts", 3)
        async with session_factory() as s:  # a post from over a day ago no longer counts
            old = (await s.scalars(select(ChannelPost).order_by(ChannelPost.id))).first()
            old.posted_at -= timedelta(hours=25)
            await s.commit()
        assert (await call("POST", f"/api/seller/products/{products[3]['id']}/post", FREE_OWNER))[0] == 200

        # ---- promotions: not on Free (codes, sale prices); codes stop working after a downgrade
        st, d = await call("POST", "/api/seller/codes", FREE_OWNER, {"code": "SAVE", "kind": "percent", "value": 10})
        assert (st, d["error"]) == (402, "plan_promotions")
        row = {"values": {}, "price": 300, "stock": 1, "compare_at": 400}
        assert (await call("PATCH", f"/api/seller/products/{vase_id}", FREE_OWNER, {"options": [], "variants": [row]}))[1]["error"] == "plan_promotions"
        row.pop("compare_at")
        assert (await call("PATCH", f"/api/seller/products/{vase_id}", FREE_OWNER, {"options": [], "variants": [row]}))[0] == 200
        await tg.say(FREE_OWNER, "🏪 Sell / My shop")
        await tg.press(FREE_OWNER, "Discount codes")
        await tg.press(FREE_OWNER, "New code")
        await tg.say(FREE_OWNER, "EID 10%")
        assert "part of the Basic and Pro plans" in tg.last(FREE_OWNER)
        assert (await call("POST", "/api/seller/codes", BASIC_OWNER, {"code": "BASIC5", "kind": "percent", "value": 5}))[0] == 200
        async with session_factory() as s:
            shop = await s.get(Shop, basic_id)
            await discounts.quote(s, basic_id, "BASIC5", Decimal(100), user_id=1)  # works on Basic
            shop.plan_expires_at = discounts.utcnow() - timedelta(minutes=1)  # the plan ran out: Free now
            await s.flush()
            with pytest.raises(discounts.BadCode):
                await discounts.quote(s, basic_id, "BASIC5", Decimal(100), user_id=1)
            on_plan(shop, "basic")
            await s.commit()

        # ---- insights: not on Free (export, low-stock alerts)
        assert (await call("POST", "/api/seller/export", FREE_OWNER, {}))[1]["error"] == "plan_insights"
        await tg.say(FREE_OWNER, "🏪 Sell / My shop")
        await tg.press(FREE_OWNER, "Export orders")
        assert "part of the Basic and Pro plans" in tg.alerts()[-1]
        async with session_factory() as s:
            assert await insights.low_stock_alerts(tg.bot, s) == 0  # Free Shop's Vase (stock 1) is not reported
            await s.commit()
        async with session_factory() as s:
            on_plan(await s.get(Shop, free_id), "basic")
            await s.commit()
        async with session_factory() as s:
            assert await insights.low_stock_alerts(tg.bot, s) == 1  # after the upgrade it is
            await s.commit()
        assert "Vase: 1" in tg.last(FREE_OWNER)

        # ---- referrals: Basic Shop invites a newcomer; their first paid plan earns 30 days
        await tg.say(BASIC_OWNER, "🏪 Sell / My shop")
        await tg.press(BASIC_OWNER, "Invite a seller")
        assert "https://t.me/testbot?start=ref_basicshop" in tg.last(BASIC_OWNER)
        await tg.say(NEWBIE, "/start ref_basicshop")
        await tg.press(NEWBIE, "English")
        assert "Basic Shop invited you" in tg.last(NEWBIE)
        await tg.say(NEWBIE, "🏪 Sell / My shop")
        await tg.say(NEWBIE, "Newbie Crafts")
        await tg.say(NEWBIE, "newbie")
        await tg.say(NEWBIE, "0911000111")
        await tg.say(NEWBIE, "Hawassa")
        async with session_factory() as s:
            newbie_shop = await s.scalar(select(Shop).where(Shop.slug == "newbie"))
            assert newbie_shop.referred_by_shop_id == basic_id
            newbie_shop.status = "active"
            before = (await s.get(Shop, basic_id)).plan_expires_at
            inv = SubscriptionInvoice(shop_id=newbie_shop.id, plan_key="basic", amount=300, provider="telebirr",
                                      account_number="1", holder_name="X")
            s.add(inv)
            await s.flush()
            referrer = await plans.invoice_paid(s, inv)
            assert referrer.id == basic_id and referrer.plan_expires_at == before + timedelta(days=30)
            inv2 = SubscriptionInvoice(shop_id=newbie_shop.id, plan_key="basic", amount=300, provider="telebirr",
                                       account_number="1", holder_name="X")
            s.add(inv2)
            await s.flush()
            assert await plans.invoice_paid(s, inv2) is None  # rewarded once
            await s.commit()

        # ---- a referrer on Free gets 30 days of Basic
        async with session_factory() as s:
            f = await s.get(Shop, free_id)
            f.plan_key, f.plan_expires_at = "free", None
            someone = User(telegram_id=9599, name="X")
            s.add(someone)
            await s.flush()
            ref_shop = Shop(owner_id=someone.id, slug="refd", name="Refd", phone="+251911000222", city="A",
                            status="active", referred_by_shop_id=free_id)
            s.add(ref_shop)
            await s.flush()
            inv3 = SubscriptionInvoice(shop_id=ref_shop.id, plan_key="pro", amount=800, provider="telebirr",
                                       account_number="1", holder_name="X")
            s.add(inv3)
            await s.flush()
            await plans.invoice_paid(s, inv3)
            assert (await effective_plan(s, f)).key == "basic"
            await s.commit()

        # ---- admin: plan figures and /planfeatures
        async with session_factory() as s:
            st_ = await moderation.stats(s)
        assert st_["plan_revenue_30d"] == 1400 and st_["plan_invoices_30d"] == 3
        await tg.say(ADMIN, "/planfeatures basic 2 50 4 yes no")
        assert "2 helpers · 50 posts/day · 4 customer messages/week · promotions on · insights off" in tg.last(ADMIN)
        await tg.say(ADMIN, "/plans")
        assert "2 helpers · 50 posts/day · 4 customer messages/week · promotions" in tg.last(ADMIN)
        await tg.say(ADMIN, "/planfeatures basic two")
        assert "Usage" in tg.last(ADMIN)
    finally:
        await client.close()
        await engine.dispose()
