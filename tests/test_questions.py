"""Ask the seller: questions reach every shop member, any member can answer (typed or one-tap, in the buyer's
language), the buyer can answer back; limits per hour, blocking, and the Mini App's question box."""

import asyncio
import os

import pytest
from aiohttp.test_utils import TestClient, TestServer

from tests.test_webapp import make_init_data

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
OWNER, HELPER, BUYER, AM_BUYER = 8001, 8002, 8003, 8004


def test_questions():
    asyncio.run(_run())


async def _run():
    from app.bot import server
    from app.bot.main import prepare_database
    from app.core.db import engine, session_factory
    from app.models import Shop, ShopMember, User
    from tests.factories import make_product, reset_database
    from tests.harness import Tg

    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        owner = User(telegram_id=OWNER, name="Owner", language="en")
        helper = User(telegram_id=HELPER, name="Helper", language="en")
        buyer = User(telegram_id=BUYER, name="Abebe Kebede", language="en", phone="+251922334455")
        am_buyer = User(telegram_id=AM_BUYER, name="Tigist", language="am")
        s.add_all([owner, helper, buyer, am_buyer])
        await s.flush()
        shop = Shop(owner_id=owner.id, slug="qs", name="Q Shop", phone="+251911223344", city="A", status="active")
        s.add(shop)
        await s.flush()
        s.add(ShopMember(shop_id=shop.id, user_id=helper.id, role="staff"))
        shoes = make_product(shop_id=shop.id, title="Running shoes", price=2500, stock=3)
        s.add(shoes)
        await s.commit()
        shoes_id = shoes.id

    tg = Tg()
    app = server.create_app(tg.bot, tg.dp, secret="s" * 20, path="/webhook/" + "s" * 20)
    client = TestClient(TestServer(app))
    await client.start_server()

    async def call(path, uid, body):
        r = await client.post(path, json=body, headers={"X-Telegram-Init-Data": make_init_data(uid)})
        return r.status, await r.json()

    try:
        # ---- the buyer asks from the product card; both members get it, with Reply / quick answers / Block
        await tg.say(BUYER, f"/start p_{shoes_id}")
        await tg.press(BUYER, "Ask the seller")
        assert "Running shoes" in tg.last(BUYER)
        await tg.say(BUYER, "Do you have size 43?")
        assert "Sent to the seller" in tg.last(BUYER)
        for member in (OWNER, HELPER):
            msg = tg.last(member)
            assert "Abebe</b> asks about <b>Running shoes" in msg and "size 43" in msg
            assert "+251922334455" not in msg and "Kebede" not in msg  # no phone, first name only
            kb = str(tg.last_markup(member))
            assert all(x in kb for x in ("Reply", "Available", "Sold out", "Tomorrow", "Block"))

        # ---- the helper replies; the buyer gets it from the shop, and can answer back
        await tg.press(HELPER, "Reply")
        await tg.say(HELPER, "Yes, 43 is available in black.")
        assert "Sent to the buyer" in tg.last(HELPER)
        assert "<b>Q Shop</b> replied (Running shoes)" in tg.last(BUYER) and "black" in tg.last(BUYER)
        await tg.press(BUYER, "Reply")
        await tg.say(BUYER, "Great, can you deliver to Bole?")
        assert "deliver to Bole" in tg.last(OWNER) and "deliver to Bole" in tg.last(HELPER)

        # ---- a one-tap answer is written in the buyer's language
        await tg.say(AM_BUYER, f"/start p_{shoes_id}")
        await tg.press(AM_BUYER, "ሻጩን ይጠይቁ")
        await tg.say(AM_BUYER, "ቀለሙ ምንድነው?")
        await tg.press(OWNER, "Available")
        assert "አዎ፣ አለ" in tg.last(AM_BUYER)

        # ---- a member can't ask their own shop
        await tg.say(OWNER, f"/start p_{shoes_id}")
        await tg.press(OWNER, "Ask the seller")
        assert "your own shop" in tg.alerts()[-1]

        # ---- at most 10 buyer messages per hour to one shop (2 sent so far)
        for i in range(8):
            await tg.press(BUYER, "Reply")
            await tg.say(BUYER, f"message {i}")
        await tg.press(BUYER, "Reply")
        await tg.say(BUYER, "one too many")
        assert "many messages" in tg.last(BUYER) and "one too many" not in tg.last(OWNER)

        # ---- blocking: the newest Block button is on Abebe's latest message
        await tg.press(OWNER, "Block this buyer")
        assert "can no longer send questions" in tg.alerts()[-1]
        st, d = await call("/api/questions", BUYER, {"product_id": shoes_id, "text": "again"})
        assert (st, d["error"]) == (409, "q_blocked")  # checked before the hourly limit
        st, d = await call("/api/questions", AM_BUYER, {"product_id": shoes_id, "text": "hello?"})
        assert st == 200 and "hello?" in tg.last(OWNER)  # another buyer is unaffected
        await tg.press(OWNER, "Allow this buyer again")
        assert "can send questions again" in tg.alerts()[-1]
        st, d = await call("/api/questions", BUYER, {"product_id": shoes_id, "text": "again"})
        assert (st, d["error"]) == (409, "q_too_many")  # allowed again, but still over this hour's limit

        # ---- the Mini App's question box
        st, d = await call("/api/questions", AM_BUYER, {"product_id": shoes_id, "text": "  "})
        assert (st, d["error"]) == (400, "q_empty")
        st, d = await call("/api/questions", OWNER, {"product_id": shoes_id, "text": "hi"})
        assert (st, d["error"]) == (409, "own_shop")
        st, d = await call("/api/questions", AM_BUYER, {"product_id": 999999, "text": "hi"})
        assert st == 404
    finally:
        await client.close()
        await engine.dispose()
