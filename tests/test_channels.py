"""Channel integration: linking by adding the bot as a channel admin, posting a product (cover photo, caption, Buy
button), posts kept current as stock/price/visibility change, importing a forwarded channel post, unlinking."""

import asyncio
import os

import pytest
from aiohttp.test_utils import TestClient, TestServer

from tests.test_webapp import make_init_data

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
OWNER, HELPER, BUYER, STRANGER = 7001, 7002, 7003, 7004
CHANNEL = -1001234567890


def test_channels():
    asyncio.run(_run())


async def _run():
    from aiogram.exceptions import TelegramBadRequest
    from aiogram.methods import EditMessageCaption
    from sqlalchemy import select

    from app.bot import server
    from app.bot.main import prepare_database
    from app.core.db import engine, session_factory
    from app.models import ChannelPost, Product, Shop, ShopChannel, ShopMember, User
    from app.services import channels
    from tests.factories import make_product, reset_database
    from tests.harness import Tg

    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        owner = User(telegram_id=OWNER, name="Owner", language="en")
        helper = User(telegram_id=HELPER, name="Helper", language="en")
        s.add_all([owner, helper])
        await s.flush()
        shop = Shop(owner_id=owner.id, slug="chan", name="Chan Shop", phone="+251911223344", city="A",
                    status="active")
        s.add(shop)
        await s.flush()
        s.add(ShopMember(shop_id=shop.id, user_id=helper.id, role="staff"))
        from app.models import ProductPhoto

        scarf = make_product(shop_id=shop.id, category_id=1, title="Silk scarf", price=700, stock=1,
                             description="Hand woven in Bahir Dar",
                             photos=[ProductPhoto(file_id="SCARF1"), ProductPhoto(file_id="SCARF2", position=1)])
        s.add(scarf)
        await s.commit()
        shop_id, scarf_id = shop.id, scarf.id

    tg = Tg()
    app = server.create_app(tg.bot, tg.dp, secret="s" * 20, path="/webhook/" + "s" * 20)
    client = TestClient(TestServer(app))
    await client.start_server()

    async def call(method, path, uid, body=None):
        r = await client.request(method, path, json=body, headers={"X-Telegram-Init-Data": make_init_data(uid)})
        return r.status, await r.json()

    async def sync():
        async with session_factory() as s:
            n = await channels.sync_posts(tg.bot, s)
            await s.commit()
        return n

    def edits():
        return tg.sent("EditMessageCaption")

    try:
        await tg.say(BUYER, "/start")
        await tg.press(BUYER, "English")

        # ---- linking: without post/edit rights, by someone who isn't an owner, then properly
        await tg.channel_admin(OWNER, CHANNEL, "Chan Channel", can_post=False)
        assert "post messages" in tg.last(OWNER)
        await tg.channel_admin(HELPER, CHANNEL, "Chan Channel")
        assert "only a shop owner can link" in tg.last(HELPER)
        await tg.channel_admin(STRANGER, CHANNEL, "Chan Channel")
        assert "only a shop owner can link" in tg.last(STRANGER)
        async with session_factory() as s:
            assert await channels.get_channel(s, shop_id) is None
        await tg.channel_admin(OWNER, CHANNEL, "Chan Channel")
        assert "Chan Channel</b> is linked to Chan Shop" in tg.last(OWNER)

        # ---- posting from the chat (staff may post): cover photo, caption, Buy button opening the product
        await tg.say(HELPER, "🏪 Sell / My shop")
        await tg.press(HELPER, "Post to channel")
        await tg.press(HELPER, "📢 Silk scarf")
        post = tg.last_call(CHANNEL, "SendPhoto")
        assert post["photo"] == "SCARF1"
        cap = post["caption"]
        assert "<b>Silk scarf</b>" in cap and "700.00 ETB" in cap and "Hand woven" in cap and "📷 2 photos" in cap
        button = post["reply_markup"]["inline_keyboard"][0][0]
        assert button["text"] == "🛒 Buy" and button["url"] == f"https://t.me/testbot?start=p_{scarf_id}"
        assert "is posted: https://t.me/c/1234567890/" in tg.last(HELPER)  # private channel link

        # ---- the post stays current: unchanged -> nothing to edit
        assert await sync() == 0
        # sold out after a buyer orders the last one
        await tg.say(BUYER, f"/start p_{scarf_id}")
        await tg.press(BUYER, "Add to cart")
        await tg.say(BUYER, "🛒 Cart")
        await tg.press(BUYER, "Checkout")
        await tg.say(BUYER, "0922334455")
        await tg.say(BUYER, "✍️ Skip, I'll type my address")
        await tg.say(BUYER, "Bole")
        await tg.press(BUYER, "Cash on delivery")
        assert await sync() == 1
        e = edits()[-1]
        assert "❌ Sold out" in e["caption"] and "700.00" not in e["caption"]
        assert e["reply_markup"]["inline_keyboard"][0][0]["text"] == "ℹ️ Details"
        assert await sync() == 0  # done once, not every minute
        # back in stock at a new price
        async with session_factory() as s:
            v = (await s.get(Product, scarf_id)).variants[0]
            v.stock, v.price = 4, 650
            await s.commit()
        assert await sync() == 1
        assert "650.00 ETB" in edits()[-1]["caption"] and edits()[-1]["reply_markup"]["inline_keyboard"][0][0]["text"] == "🛒 Buy"
        # hidden by the seller: no longer available, no button
        async with session_factory() as s:
            (await s.get(Product, scarf_id)).status = "hidden"
            await s.commit()
        assert await sync() == 1
        assert "No longer available" in edits()[-1]["caption"] and "reply_markup" not in edits()[-1]
        # deleted in the channel: the edit fails, the post is no longer kept current
        async with session_factory() as s:
            (await s.get(Product, scarf_id)).status = "active"
            await s.commit()
        tg.session.fail_next["EditMessageCaption"] = TelegramBadRequest(
            method=EditMessageCaption(chat_id=CHANNEL, message_id=1), message="Bad Request: message to edit not found")
        n_edits = len(edits())
        await sync()
        assert await sync() == 0 and len(edits()) == n_edits + 1  # tried once, then left alone
        async with session_factory() as s:
            assert [p.active for p in (await s.scalars(select(ChannelPost))).all()] == [False]

        # ---- importing: the owner forwards an album post from the channel (photos arrive at the same time)
        cap = "Leather bag\nGenuine leather, two pockets\nPrice: 1,200"
        await asyncio.gather(
            tg.forward_photo(OWNER, CHANNEL, caption=cap, media_group_id="alb1"),
            tg.forward_photo(OWNER, CHANNEL, media_group_id="alb1"),
            tg.forward_photo(OWNER, CHANNEL, media_group_id="alb1"),
        )
        assert sum("Got the post" in x for x in tg.texts(OWNER)) == 1
        await tg.press(OWNER, "Done")
        assert "Leather bag</b>, 1,200.00 ETB" in tg.last(OWNER) and "How many" in tg.last(OWNER)  # price found
        await tg.say(OWNER, "5")
        await tg.press(OWNER, "New")
        await tg.press(OWNER, "Skip")
        await tg.press(OWNER, "Fashion")
        assert "saved" in tg.last(OWNER) and tg.find_button(OWNER, "Post to channel")  # offered right away
        async with session_factory() as s:
            bag = await s.scalar(select(Product).where(Product.title == "Leather bag"))
            assert len(bag.photos) == 3 and bag.variants[0].price == 1200 and bag.variants[0].stock == 5
            assert bag.description.startswith("Genuine leather, two pockets")
        # a post without a price: asked for it
        await tg.forward_photo(OWNER, CHANNEL, caption="Wool hat\nWarm")
        await tg.press(OWNER, "Done")
        assert "couldn't find a price" in tg.last(OWNER)
        await tg.say(OWNER, "/cancel")

        # ---- dashboard: post and unlink (owner only)
        st, d = await call("GET", "/api/seller/settings", OWNER)
        assert d["channel"] == {"title": "Chan Channel", "username": None}
        st, d = await call("POST", f"/api/seller/products/{bag.id}/post", HELPER)
        assert st == 200 and d["url"].startswith("https://t.me/c/1234567890/")
        assert (await call("DELETE", "/api/seller/channel", HELPER))[1]["error"] == "owner_only"
        st, d = await call("DELETE", "/api/seller/channel", OWNER)
        assert st == 200 and d["channel"] is None and tg.last_call(CHANNEL, "LeaveChat")
        assert (await call("POST", f"/api/seller/products/{bag.id}/post", OWNER))[1]["error"] == "no_channel"

        # ---- a public channel gets a public post link; removing the bot unlinks it and tells the owner
        await tg.channel_admin(OWNER, CHANNEL, "Chan Channel", username="chanshop")
        st, d = await call("POST", f"/api/seller/products/{bag.id}/post", OWNER)
        assert d["url"].startswith("https://t.me/chanshop/")
        await tg.channel_admin(OWNER, CHANNEL, "Chan Channel", status="left")
        assert "removed from channel" in tg.last(OWNER)
        async with session_factory() as s:
            assert (await s.scalars(select(ShopChannel))).all() == []
            assert all(not p.active for p in (await s.scalars(select(ChannelPost))).all())
    finally:
        await client.close()
        await engine.dispose()
