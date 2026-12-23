"""Messages to past buyers: only buyers with a delivered order get them (not opted out, not shop members); the plan's
weekly limit; the chat flow with a preview; the dashboard with a product; sending in the background with failures
counted; and the buyer's stop button and undo."""

import asyncio
import os
from decimal import Decimal

import pytest
from aiohttp.test_utils import TestClient, TestServer

from tests.test_webapp import make_init_data

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
OWNER, B1, B2, B3, B_CANCELLED = 9501, 9502, 9503, 9504, 9505


def test_broadcasts():
    asyncio.run(_run())


async def _run():
    from aiogram.exceptions import TelegramForbiddenError
    from aiogram.methods import SendMessage
    from sqlalchemy import select

    from app.bot import server
    from app.bot.main import customer_messages, prepare_database
    from app.core.db import engine, session_factory
    from app.models import Broadcast, Order, ProductPhoto, Shop, ShopOptOut, User
    from app.services import broadcasts
    from tests.factories import make_product, on_plan, reset_database
    from tests.harness import Tg

    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        users = {tid: User(telegram_id=tid, name=f"U{tid}", language="en") for tid in (OWNER, B1, B2, B3, B_CANCELLED)}
        s.add_all(users.values())
        await s.flush()
        shop = Shop(owner_id=users[OWNER].id, slug="bc", name="Bc Shop", phone="+251911223344", city="A", status="active")
        s.add(shop)
        await s.flush()
        dress = make_product(shop_id=shop.id, title="Dress", price=900, stock=4, photos=[ProductPhoto(file_id="dress-photo", position=0)])
        s.add(dress)
        n = 0
        for tid, status in ((B1, "delivered"), (B2, "delivered"), (B2, "delivered"), (B3, "delivered"),
                            (B_CANCELLED, "cancelled"), (OWNER, "delivered")):
            n += 1
            s.add(Order(code=f"M-90{n:04d}", buyer_id=users[tid].id, shop_id=shop.id, phone="+251922334455",
                        subtotal=Decimal(900), total=Decimal(900), status=status))
        await s.commit()
        shop_id, dress_id = shop.id, dress.id

    tg = Tg()
    app = server.create_app(tg.bot, tg.dp, secret="s" * 20, path="/webhook/" + "s" * 20)
    client = TestClient(TestServer(app))
    await client.start_server()

    async def call(method, path, uid, body=None):
        r = await client.request(method, path, json=body, headers={"X-Telegram-Init-Data": make_init_data(uid)})
        return r.status, await r.json()

    try:
        # ---- recipients: delivered orders only, each buyer once, the owner left out
        async with session_factory() as s:
            assert await broadcasts.count_recipients(s, shop_id) == 3

        # ---- on Free: not in the plan
        await tg.say(OWNER, "🏪 Sell / My shop")
        await tg.press(OWNER, "Message my customers")
        assert "Buyers who received an order from you: 3" in tg.last(OWNER) and "Basic and Pro" in tg.last(OWNER)
        st, d = await call("GET", "/api/seller/broadcasts", OWNER)
        assert (d["recipients"], d["used"], d["limit"]) == (3, 0, 0)
        st, d = await call("POST", "/api/seller/broadcasts", OWNER, {"text": "Hello"})
        assert (st, d["error"]) == (402, "plan_broadcasts")

        # ---- on Basic (1 a week): the chat flow with a preview
        async with session_factory() as s:
            on_plan(await s.get(Shop, shop_id), "basic")
            await s.commit()
        await tg.press(OWNER, "Message my customers")
        assert "This week: 0 of 1" in tg.last(OWNER)
        await tg.say(OWNER, "x" * 701)
        assert "too long" in tg.last(OWNER)
        await tg.say(OWNER, "New dresses arrived <today>!")
        texts = tg.texts(OWNER)
        assert "📣 <b>Bc Shop</b>\n\nNew dresses arrived &lt;today&gt;!" in texts[-2]  # escaped
        assert "Send this to 3 customers?" in texts[-1]
        await tg.press(OWNER, "Send to 3 customers")
        assert "Sending now" in tg.last(OWNER)

        # ---- the background task sends it; one buyer has blocked the bot
        tg.session.fail_next["SendMessage"] = TelegramForbiddenError(method=SendMessage(chat_id=B1, text="x"), message="blocked")
        await customer_messages(tg.bot)
        for b in (B2, B3):
            assert "New dresses arrived" in tg.last(b) and tg.find_button(b, "Stop messages from this shop")
        assert not any("New dresses" in x for x in tg.texts(B_CANCELLED))
        assert sum("New dresses" in x for x in tg.texts(OWNER)) == 1  # only the preview
        assert "reached 2 customers. 1 couldn't" in tg.last(OWNER)
        async with session_factory() as s:
            b = await s.scalar(select(Broadcast))
            assert (b.status, b.sent, b.failed) == ("done", 2, 1)
        calls = len(tg.session.calls)
        await customer_messages(tg.bot)  # nothing left to send
        assert len(tg.session.calls) == calls

        # ---- the weekly limit
        await tg.press(OWNER, "Message my customers")
        assert "used this week's messages" in tg.last(OWNER)
        st, d = await call("POST", "/api/seller/broadcasts", OWNER, {"text": "Again"})
        assert (st, d["error"]) == (402, "plan_broadcasts")

        # ---- a buyer stops this shop's messages, then undoes it
        await tg.press(B2, "Stop messages from this shop")
        assert "won't get messages from Bc Shop" in tg.last(B2)
        async with session_factory() as s:
            assert await s.scalar(select(ShopOptOut.id)) and await broadcasts.count_recipients(s, shop_id) == 2
        await tg.press(B2, "Undo")
        assert "get messages from Bc Shop again" in tg.last(B2)
        await tg.press(B2, "Stop messages from this shop")  # and stops again for the next part

        # ---- on Pro (3 a week): from the dashboard, with a product photo; staff can't
        async with session_factory() as s:
            on_plan(await s.get(Shop, shop_id), "pro")
            await s.commit()
        st, d = await call("GET", "/api/seller/broadcasts", OWNER)
        assert (d["recipients"], d["used"], d["limit"]) == (2, 1, 3) and d["products"] == [{"id": dress_id, "title": "Dress"}]
        assert (await call("POST", "/api/seller/broadcasts", OWNER, {"text": " "}))[1]["error"] == "bc_text"
        assert (await call("POST", "/api/seller/broadcasts", OWNER, {"text": "Hi", "product_id": 999}))[1]["error"] == "bc_product"
        assert (await call("GET", "/api/seller/broadcasts", B1))[0] == 403  # not a shop member
        st, d = await call("POST", "/api/seller/broadcasts", OWNER, {"text": "Eid sale", "product_id": dress_id})
        assert st == 200 and d["used"] == 2 and d["recent"][0]["status"] == "queued"
        await customer_messages(tg.bot)
        photos = [x for x in tg.sent("SendPhoto") if x["photo"] == "dress-photo"]
        assert {x["chat_id"] for x in photos} == {B1, B3}  # B2 stopped them
        assert "Eid sale" in photos[0]["caption"] and "Dress" in photos[0]["caption"] and tg.find_button(B3, "Stop messages")
    finally:
        await client.close()
        await engine.dispose()
