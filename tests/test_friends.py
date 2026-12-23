"""Invite a friend: the seller sets the reward (promotions plans only); a buyer with a delivered order shares a
personal link; a new customer who opens it gets a personal code (no one else can use it) filled in at checkout;
when the friend's first order is delivered the inviter gets the same reward, once."""

import asyncio
import os
from decimal import Decimal

import pytest
from aiohttp.test_utils import TestClient, TestServer

from tests.test_webapp import make_init_data

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
OWNER, INVITER, FRIEND, STRANGER, OLD_CUSTOMER = 9601, 9602, 9603, 9604, 9605


def test_friends():
    asyncio.run(_run())


async def _run():
    from sqlalchemy import select

    from app.bot import server
    from app.bot.main import prepare_database
    from app.core.db import engine, session_factory
    from app.models import DiscountCode, Order, Shop, User
    from tests.factories import make_product, on_plan, reset_database
    from tests.harness import Tg

    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        users = {tid: User(telegram_id=tid, name=f"Name{tid} X", language="en")
                 for tid in (OWNER, INVITER, FRIEND, STRANGER, OLD_CUSTOMER)}
        s.add_all(users.values())
        await s.flush()
        shop = Shop(owner_id=users[OWNER].id, slug="fr", name="Friend Shop", phone="+251911223344", city="A", status="active")
        s.add(shop)
        await s.flush()
        bag = make_product(shop_id=shop.id, title="Bag", price=1000, stock=10)
        s.add(bag)
        for i, tid in enumerate((INVITER, OLD_CUSTOMER)):
            s.add(Order(code=f"M-80000{i}", buyer_id=users[tid].id, shop_id=shop.id, phone="+251922334455",
                        subtotal=Decimal(1000), total=Decimal(1000), status="delivered"))
        await s.commit()
        shop_id, bag_vid = shop.id, bag.variants[0].id

    tg = Tg()
    app = server.create_app(tg.bot, tg.dp, secret="s" * 20, path="/webhook/" + "s" * 20)
    client = TestClient(TestServer(app))
    await client.start_server()

    async def call(method, path, uid, body=None):
        r = await client.request(method, path, json=body, headers={"X-Telegram-Init-Data": make_init_data(uid)})
        return r.status, await r.json()

    try:
        # ---- the seller sets the reward: only on a plan with promotions, 1-50%
        st, d = await call("PATCH", "/api/seller/shop", OWNER, {"friend_reward": {"kind": "percent", "value": 10}})
        assert (st, d["error"]) == (402, "plan_promotions")
        async with session_factory() as s:
            on_plan(await s.get(Shop, shop_id), "basic")
            await s.commit()
        st, d = await call("PATCH", "/api/seller/shop", OWNER, {"friend_reward": {"kind": "percent", "value": 60}})
        assert (st, d["error"]) == (400, "friend_reward")
        st, d = await call("PATCH", "/api/seller/shop", OWNER, {"friend_reward": {"kind": "percent", "value": 10}})
        assert d["shop"]["friend_reward"] == {"kind": "percent", "value": 10.0}

        # ---- only a buyer with a delivered order can invite
        st, d = await call("GET", f"/api/shops/{shop_id}", INVITER)
        assert d["can_invite"] is True and d["friend_reward"] == "10%" and d["my_code"] is None
        assert (await call("POST", f"/api/shops/{shop_id}/invite", STRANGER))[0] == 403
        st, d = await call("POST", f"/api/shops/{shop_id}/invite", INVITER)
        link = d["link"]
        assert "?start=f_" in link and "10% off" in d["text"]
        assert (await call("POST", f"/api/shops/{shop_id}/invite", INVITER))[1]["link"] == link  # the same link again
        token = link.split("start=")[1]

        # ---- who can use the link
        await tg.say(INVITER, f"/start {token}")
        assert "your own invite link" in " ".join(tg.texts(INVITER))
        await tg.say(OLD_CUSTOMER, f"/start {token}")
        assert "only for new customers" in " ".join(tg.texts(OLD_CUSTOMER))
        await tg.say(FRIEND, f"/start {token}")
        welcome = next(x for x in tg.texts(FRIEND) if "invited you" in x)
        assert "Name9602 invited you to <b>Friend Shop</b>" in welcome and "10% off your first order" in welcome
        code = welcome.split("<code>")[1].split("</code>")[0]
        assert code.startswith("FRIEND-")
        await tg.say(FRIEND, f"/start {token}")
        assert "already have a welcome code" in tg.last(FRIEND) or any("already have a welcome code" in x for x in tg.texts(FRIEND))

        # ---- the code is personal and filled in at checkout; the seller's code list leaves it out
        st, d = await call("GET", f"/api/shops/{shop_id}", FRIEND)
        assert d["my_code"] == code and d["can_invite"] is False
        st, d = await call("GET", f"/api/shops/{shop_id}/price?qty=1&code={code}&subtotal=1000", STRANGER)
        assert (st, d["error"]) == (409, "code_unknown")
        assert (await call("GET", f"/api/shops/{shop_id}/price?qty=1&code={code}&subtotal=1000", FRIEND))[1]["discount"] == 100
        assert (await call("GET", "/api/seller/settings", OWNER))[1]["discount_codes"] == []

        body = {"shop_id": shop_id, "items": [{"variant_id": bag_vid, "qty": 1}], "phone": "0922334455",
                "address": "Bole", "method": "cod", "discount_code": code}
        st, d = await call("POST", "/api/checkout", FRIEND, body)
        assert st == 200 and d["order"]["total"] == 900
        oid = d["order"]["id"]
        assert (await call("GET", f"/api/shops/{shop_id}", FRIEND))[1]["my_code"] is None  # used

        # ---- the friend's order arrives: the inviter gets a code; the friend is offered their own invite link
        for s_ in ("accepted", "packed", "shipped"):
            await call("POST", f"/api/seller/orders/{oid}/status", OWNER, {"status": s_})
        assert not any("got their order" in x for x in tg.texts(INVITER))
        assert (await call("POST", f"/api/orders/{oid}/received", FRIEND))[0] == 200
        reward = next(x for x in tg.texts(INVITER) if "got their order" in x)
        inviter_code = reward.split("<code>")[1].split("</code>")[0]
        assert inviter_code.startswith("FRIEND-") and inviter_code != code and "10% off your next order" in reward
        offer = next(x for x in tg.texts(FRIEND) if "Invite a friend" in x)
        assert "Friend Shop" in offer
        share = next(b["url"] for row in tg.last_markup(FRIEND)["inline_keyboard"] for b in row if b.get("url"))
        assert share.startswith("https://t.me/share/url?url=") and "start%3Df_" in share

        # ---- a second delivered order earns nothing more
        body.pop("discount_code")
        oid2 = (await call("POST", "/api/checkout", FRIEND, body))[1]["order"]["id"]
        for s_ in ("accepted", "packed", "shipped"):
            await call("POST", f"/api/seller/orders/{oid2}/status", OWNER, {"status": s_})
        await call("POST", f"/api/orders/{oid2}/received", FRIEND)
        assert sum("got their order" in x for x in tg.texts(INVITER)) == 1
        async with session_factory() as s:
            personal = (await s.scalars(select(DiscountCode).where(DiscountCode.user_id.is_not(None)))).all()
            assert len(personal) == 2

        # ---- the chat checkout fills in the inviter's new code
        await tg.say(INVITER, "/start shop_fr")
        await tg.press(INVITER, "All products")
        await tg.press(INVITER, "Add to cart")
        await tg.say(INVITER, "🛒 Cart")
        await tg.press(INVITER, "Checkout")
        await tg.say(INVITER, "0922334455")
        await tg.say(INVITER, "✍️ Skip, I'll type my address")
        await tg.say(INVITER, "Bole, near Edna Mall")
        assert inviter_code in tg.last(INVITER) and "900.00 ETB" in tg.last(INVITER)
    finally:
        await client.close()
        await engine.dispose()
