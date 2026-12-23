""""Sold" counts and shop stars: what counts as sold, the thresholds and steps, and where they show (channel posts,
the chat's product card, the app)."""

import asyncio
import os
from decimal import Decimal

import pytest
from aiohttp.test_utils import TestClient, TestServer

from tests.test_webapp import make_init_data

URL = os.environ.get("TEST_DATABASE_URL")
BUYER = 9801


def test_steps():
    from app.services.social_proof import shown

    assert [shown(n) for n in (0, 2, 3, 9, 10, 49, 57, 120, 1200)] == [
        None, None, (3, False), (9, False), (10, True), (10, True), (50, True), (100, True), (1000, True)]


@pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
def test_social_proof():
    asyncio.run(_run())


async def _run():
    from app.bot import server
    from app.bot.main import prepare_database
    from app.core.db import engine, session_factory
    from app.models import Order, OrderItem, Shop, User
    from app.services import channels, social_proof
    from tests.factories import make_product, reset_database
    from tests.harness import Tg

    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        owner = User(telegram_id=9800, name="Owner", language="en")
        buyer = User(telegram_id=BUYER, name="B", language="en")
        s.add_all([owner, buyer])
        await s.flush()
        shop = Shop(owner_id=owner.id, slug="sp", name="Proof Shop", phone="+251911223344", city="A", status="active",
                    rating_avg=Decimal("4.8"), rating_count=23)
        s.add(shop)
        await s.flush()
        lamp = make_product(shop_id=shop.id, title="Lamp", price=100, stock=50)
        s.add(lamp)
        await s.flush()
        for i, (status, qty) in enumerate((("placed", 2), ("delivered", 3), ("cancelled", 5), ("refused", 4),
                                           ("awaiting_payment", 7))):
            o = Order(code=f"M-70000{i}", buyer_id=buyer.id, shop_id=shop.id, phone="+251922334455",
                      subtotal=Decimal(100 * qty), total=Decimal(100 * qty), status=status)
            s.add(o)
            await s.flush()
            s.add(OrderItem(order_id=o.id, product_id=lamp.id, variant_id=lamp.variants[0].id, title="Lamp", price=100, qty=qty))
        await s.commit()
        shop_id, lamp_id = shop.id, lamp.id

    tg = Tg()
    app = server.create_app(tg.bot, tg.dp, secret="s" * 20, path="/webhook/" + "s" * 20)
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        async with session_factory() as s:
            sold = await social_proof.sold_counts(s, [lamp_id])
            assert sold == {lamp_id: 5}  # placed + delivered only
            shop = await s.get(Shop, shop_id)
            from app.models import Product
            lamp = await s.get(Product, lamp_id)
            caption, _ = channels.render(lamp, shop, "en", "testbot", social_proof.Facts(sold))
            assert "🔥 5 sold · ⭐ 4.8 (23)" in caption
            caption_am, _ = channels.render(lamp, shop, "am", "testbot", social_proof.Facts({lamp_id: 57}))
            assert "🔥 ከ50 በላይ ተሽጧል" in caption_am
            shop.rating_count = 2  # too few reviews: no stars
            assert "⭐" not in channels.render(lamp, shop, "en", "testbot", social_proof.Facts({lamp_id: 5}))[0]
            assert "sold" not in channels.render(lamp, shop, "en", "testbot", social_proof.Facts({lamp_id: 2}))[0]

        r = await client.get(f"/api/products/{lamp_id}", headers={"X-Telegram-Init-Data": make_init_data(BUYER)})
        assert (await r.json())["product"]["sold"] == [5, False]
        r = await client.get(f"/api/shops/{shop_id}/products", headers={"X-Telegram-Init-Data": make_init_data(BUYER)})
        assert (await r.json())["items"][0]["sold"] == [5, False]

        await tg.say(BUYER, f"/start p_{lamp_id}")
        assert "🔥 5 sold · ⭐ 4.8 (23)" in tg.last(BUYER)
    finally:
        await client.close()
        await engine.dispose()
