"""Product links: t.me/<bot>?start=p_<id> opens the product card in the chat (also for a new user, after they pick a
language); hidden products, inactive shops and unknown ids say the product is no longer available."""

import asyncio
import os

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
SELLER, BUYER, NEWBIE = 6001, 6002, 6003


def test_product_links():
    asyncio.run(_run())


async def _run():
    from app.bot.main import prepare_database
    from app.core.db import engine, session_factory
    from app.models import Shop, User
    from app.services.catalog import product_link
    from tests.factories import make_product, reset_database
    from tests.harness import Tg

    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        owner = User(telegram_id=SELLER, name="S", language="en")
        s.add(owner)
        await s.flush()
        shop = Shop(owner_id=owner.id, slug="lnk", name="Link Shop", phone="+251911223344", city="A", status="active")
        s.add(shop)
        await s.flush()
        lamp = make_product(shop_id=shop.id, title="Desk lamp", price=450, stock=3, description="Warm light")
        hidden = make_product(shop_id=shop.id, title="Secret", price=1, stock=1, status="hidden")
        s.add_all([lamp, hidden])
        await s.commit()
        lamp_id, hidden_id, shop_id = lamp.id, hidden.id, shop.id

    assert product_link("testbot", 7) == "https://t.me/testbot?start=p_7"
    tg = Tg()
    try:
        await tg.say(BUYER, "/start")
        await tg.press(BUYER, "English")
        await tg.say(BUYER, f"/start p_{lamp_id}")
        assert "Desk lamp" in tg.last(BUYER) and "Warm light" in tg.last(BUYER) and tg.find_button(BUYER, "Add to cart")
        await tg.press(BUYER, "Add to cart")  # the card works like any other
        await tg.say(BUYER, "🛒 Cart")
        assert "Desk lamp" in tg.last(BUYER)
        for bad in (f"p_{hidden_id}", "p_999999"):
            await tg.say(BUYER, f"/start {bad}")
            assert "no longer available" in tg.last(BUYER), bad

        # a new user picks a language first, then lands on the product
        await tg.say(NEWBIE, f"/start p_{lamp_id}")
        await tg.press(NEWBIE, "English")
        assert "Desk lamp" in tg.last(NEWBIE)

        # an inactive shop hides its products
        async with session_factory() as s:
            (await s.get(Shop, shop_id)).status = "suspended"
            await s.commit()
        await tg.say(BUYER, f"/start p_{lamp_id}")
        assert "no longer available" in tg.last(BUYER)
    finally:
        await engine.dispose()
