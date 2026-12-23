"""Inline sharing: "@bot <words>" lists matching products as cards with a Buy button; a shop member sees only their
shop, everyone else all active shops; hidden products and inactive shops never appear."""

import asyncio
import os

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
OWNER_A, OWNER_B, BUYER = 9401, 9402, 9403


def test_inline():
    asyncio.run(_run())


async def _run():
    from app.bot.main import prepare_database
    from app.core.db import engine, session_factory
    from app.models import ProductPhoto, Shop, User
    from tests.factories import make_product, reset_database
    from tests.harness import Tg

    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        a = User(telegram_id=OWNER_A, name="A", language="en")
        b = User(telegram_id=OWNER_B, name="B", language="en")
        s.add_all([a, b])
        await s.flush()
        shop_a = Shop(owner_id=a.id, slug="aa", name="Shop A", phone="+251911223344", city="A", status="active")
        shop_b = Shop(owner_id=b.id, slug="bb", name="Shop B", phone="+251911223355", city="B", status="active")
        s.add_all([shop_a, shop_b])
        await s.flush()
        red = make_product(shop_id=shop_a.id, title="Red shoes", price=900, stock=2,
                           photos=[ProductPhoto(file_id="RED1")])
        blue = make_product(shop_id=shop_b.id, title="Blue shoes", price=950, stock=1)
        hidden = make_product(shop_id=shop_a.id, title="Hidden shoes", price=1, stock=1, status="hidden")
        s.add_all([red, blue, hidden])
        await s.commit()
        red_id = red.id

    tg = Tg()

    def results():
        return tg.sent("AnswerInlineQuery")[-1]

    try:
        await tg.inline(BUYER, "shoes")
        ans = results()
        assert ans["is_personal"] is True
        titles = {r["title"] for r in ans["results"]}
        assert titles == {"Red shoes", "Blue shoes"}  # both shops, never the hidden one
        red_r = next(r for r in ans["results"] if r["title"] == "Red shoes")
        assert red_r["type"] == "photo" and red_r["photo_file_id"] == "RED1" and "900.00 ETB" in red_r["caption"]
        assert red_r["reply_markup"]["inline_keyboard"][0][0]["url"] == f"https://t.me/testbot?start=p_{red_id}"
        blue_r = next(r for r in ans["results"] if r["title"] == "Blue shoes")
        assert blue_r["type"] == "article" and "Blue shoes" in blue_r["input_message_content"]["message_text"]

        await tg.inline(OWNER_A, "")  # a member sees their own shop only, even with no words typed
        assert [r["title"] for r in results()["results"]] == ["Red shoes"]
        await tg.inline(BUYER, "red")
        assert [r["title"] for r in results()["results"]] == ["Red shoes"]
        await tg.inline(BUYER, "100%")  # typed % and _ are literal
        assert results()["results"] == []

        async with session_factory() as s:
            (await s.get(Shop, shop_b.id)).status = "suspended"
            await s.commit()
        await tg.inline(BUYER, "shoes")
        assert [r["title"] for r in results()["results"]] == ["Red shoes"]
    finally:
        await engine.dispose()
