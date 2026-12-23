"""Chat: a product with options shows its details, asks the buyer to choose a variant, and the cart, the order and the
stock follow that variant."""

import asyncio
import os
from decimal import Decimal

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
SELLER, BUYER = 2101, 3101


def test_chat_variants():
    asyncio.run(_run())


async def _run():
    from sqlalchemy import select

    from app.bot.main import prepare_database
    from tests.factories import reset_database
    from app.core.db import Base, engine, init_db, session_factory
    from app.models import OrderItem, Product, Shop, User
    from app.services import variants
    from tests.factories import make_product
    from tests.harness import Tg

    await engine.dispose()
    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        owner = User(telegram_id=SELLER, name="Seller", language="en")
        s.add(owner)
        await s.flush()
        shop = Shop(owner_id=owner.id, slug="tees", name="Tees", phone="+251911223344", city="Addis", status="active")
        s.add(shop)
        await s.flush()
        shirt = Product(shop_id=shop.id, category_id=1, title="T-shirt", brand="Habesha Wear", condition="new",
                        attributes={"Material": "Cotton"}, options=[], variants=[], photos=[])
        options = [{"name": "Size", "values": ["S", "M", "L"]}]
        variants.set_variants(shirt, options, [
            {"values": {"Size": "S"}, "price": Decimal(500), "stock": 2, "sku": "", "active": True},
            {"values": {"Size": "M"}, "price": Decimal(550), "stock": 0, "sku": "", "active": True},
            {"values": {"Size": "L"}, "price": Decimal(600), "stock": 1, "sku": "", "active": False},
        ])
        s.add(shirt)
        await s.commit()

    tg = Tg()
    try:
        await tg.say(BUYER, "/start shop_tees")
        await tg.press(BUYER, "English")
        await tg.press(BUYER, "All products")
        card = tg.last(BUYER)  # the product arrives as a full card
        assert "from 500.00 ETB" in card  # sizes cost different amounts; the lowest in-stock price is shown
        assert "\n\n\n" not in card  # no description: no empty paragraph left behind
        assert "Habesha Wear" in card and "New" in card and "Size: S, M\n" in card and "Material: Cotton" in card
        assert "In stock: 2" in card  # the switched-off L does not count
        assert not tg.find_button(BUYER, "Add to cart")  # a size must be chosen first
        await tg.press(BUYER, "Choose options")
        assert "Which one of" in tg.last(BUYER)
        kb = str(tg.last_markup(BUYER))
        assert "S — 500.00 ETB" in kb
        assert "M — sold out 🔔" in kb and "L —" not in kb  # sold out offers an alert, switched off hidden
        await tg.press(BUYER, "M — sold out")
        assert "when it's back" in tg.alerts()[-1]  # not added to the cart: a back-in-stock request
        await tg.press(BUYER, "S —")
        await tg.press(BUYER, "S —")
        await tg.press(BUYER, "S —")  # only 2 in stock
        assert "Out of stock" in tg.alerts()[-1]
        await tg.say(BUYER, "🛒 Cart")
        assert "T-shirt (S) × 2" in tg.last(BUYER)
        await tg.press(BUYER, "Checkout")
        await tg.say(BUYER, "0922334455")
        await tg.say(BUYER, "✍️ Skip, I'll type my address")
        await tg.say(BUYER, "Bole")
        assert "T-shirt (S) × 2" in tg.last(BUYER)
        await tg.press(BUYER, "Cash on delivery")
        assert "placed" in " ".join(tg.texts(BUYER)[-2:])
        async with session_factory() as s:
            p = await s.scalar(select(Product).where(Product.title == "T-shirt"))
            assert {v.option_values["Size"]: v.stock for v in p.variants} == {"S": 0, "M": 0, "L": 1}
            line = await s.scalar(select(OrderItem))
            assert (line.variant_label, line.qty, line.price) == ("S", 2, 500)
        assert any("T-shirt (S) × 2" in x for x in tg.texts(SELLER))  # the seller is told which size

        # ---- shop profile: the header becomes a photo card with the shop's info and link buttons
        async with session_factory() as s:
            sh = await s.get(Shop, shop.id)
            sh.cover_file_id, sh.hours, sh.address = "COVER1", "Mon–Sat 9–19", "Bole road"
            sh.links = {"telegram": "tees_et", "instagram": "tees.et"}
            await s.commit()
        await tg.say(BUYER, "/start shop_tees")
        header = tg.last_call(BUYER, "SendPhoto")
        assert header["photo"] == "COVER1" and "Mon–Sat 9–19" in header["caption"] and "Bole road" in header["caption"]
        assert "0 orders delivered" in header["caption"]  # the order above is placed, not delivered yet
        urls = [b.get("url") for row in header["reply_markup"]["inline_keyboard"] for b in row if b.get("url")]
        assert urls == ["https://t.me/tees_et", "https://instagram.com/tees.et"]

        # ---- paging: 5 cards per tap, then a "Show more" button for the rest
        async with session_factory() as s:
            for i in range(6):
                s.add(make_product(shop_id=shop.id, title=f"Extra {i}", price=10 + i, stock=1,
                                   description="Full description " * 3))
            await s.commit()
        await tg.say(BUYER, "/start shop_tees")
        n = len(tg.texts(BUYER))
        await tg.press(BUYER, "All products")
        cards = tg.texts(BUYER)[n:]
        assert len(cards) == 6 and "more products" in cards[-1]  # 5 cards + the hint
        assert [c.split("\n")[0] for c in cards[:5]] == [f"<b>Extra {i}</b>" for i in (5, 4, 3, 2, 1)]  # newest first
        assert "Full description Full description" in cards[0]  # the description is on the card
        n = len(tg.texts(BUYER))
        await tg.press(BUYER, "Show more products")
        rest = tg.texts(BUYER)[n:]
        assert [c.split("\n")[0] for c in rest] == ["<b>Extra 0</b>", "<b>T-shirt</b>"]  # no further button
    finally:
        await engine.dispose()
