"""Chat checkout: optional location (share / skip / cancel), the keyboard goes away, saved addresses are reused and can be removed."""

import asyncio
import os

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
SELLER, BUYER = 2001, 3001


def test_chat_checkout_addresses():
    asyncio.run(_run())


async def _run():
    from sqlalchemy import select

    from app.bot.main import prepare_database
    from app.core.db import Base, engine, init_db, session_factory
    from app.models import Order, Product, SavedAddress, Shop, User
    from tests.factories import make_product
    from tests.harness import Tg

    await engine.dispose()
    async with engine.begin() as c:
        await c.run_sync(Base.metadata.drop_all)
    await init_db()
    await prepare_database()
    async with session_factory() as s:
        owner = User(telegram_id=SELLER, name="Seller", language="en")
        s.add(owner)
        await s.flush()
        shop = Shop(
            owner_id=owner.id,
            slug="stall",
            name="Stall",
            phone="+251911223344",
            city="Addis",
            status="active",
        )
        s.add(shop)
        await s.flush()
        s.add(
            make_product(shop_id=shop.id, category_id=1, title="Shoes", price=100, stock=50)
        )
        await s.commit()

    tg = Tg()
    try:
        await tg.say(BUYER, "/start shop_stall")
        await tg.press(BUYER, "English")

        async def start_checkout():
            await tg.press(BUYER, "Add to cart")
            await tg.say(BUYER, "🛒 Cart")
            await tg.press(BUYER, "Checkout")

        async def db_addresses():
            async with session_factory() as s:
                return (
                    await s.scalars(select(SavedAddress).order_by(SavedAddress.id))
                ).all()

        await tg.press(BUYER, "All products")
        assert "Shoes" in tg.last(BUYER) and tg.find_button(BUYER, "Add to cart")

        def removed_keyboard(text):
            """The message containing `text` was sent with remove_keyboard (the reply keyboard is gone)."""
            sent = [
                d
                for n, d in tg.session.calls
                if n == "SendMessage"
                and d.get("chat_id") == BUYER
                and text in (d.get("text") or "")
            ]
            return bool(sent) and sent[-1]["reply_markup"].get("remove_keyboard") is True

        # ---- first checkout: no saved address yet. Phone first (with a Cancel button), then the optional location step
        await start_checkout()
        kb = tg.last_markup(BUYER)["keyboard"]
        assert [r[0]["text"] for r in kb] == ["📱 Share my number", "❌ Cancel"]
        assert kb[0][0].get("request_contact") is True
        await tg.say(BUYER, "❌ Cancel")  # cancelling at the phone step works too
        assert "Cancelled" in tg.last(BUYER) and "🛒 Cart" in str(tg.last_markup(BUYER))
        await tg.say(BUYER, "🛒 Cart")
        await tg.press(BUYER, "Checkout")
        await tg.say(BUYER, "0922334455")
        kb = tg.last_markup(BUYER)["keyboard"]
        assert [r[0]["text"] for r in kb] == [
            "📍 Share location",
            "✍️ Skip, I'll type my address",
            "❌ Cancel",
        ]
        assert kb[0][0].get("request_location") is True and not kb[1][0].get(
            "request_location"
        )  # only the first asks for a pin
        assert "optional" in tg.last(BUYER)

        # ---- cancel from the location step: nothing is placed, the menu is back, the cart is kept
        await tg.say(BUYER, "❌ Cancel")
        assert (
            "Cancelled" in tg.last(BUYER)
            and "keyboard" in tg.last_markup(BUYER)
            and "🛒 Cart" in str(tg.last_markup(BUYER))
        )
        await tg.say(BUYER, "🛒 Cart")
        assert "Shoes" in tg.last(BUYER)
        await tg.press(
            BUYER, "Checkout"
        )  # phone is remembered: straight to the location step
        assert "optional" in tg.last(BUYER)

        # ---- skip the pin: the keyboard is removed and the buyer types the address (Change location / Cancel offered)
        await tg.say(BUYER, "✍️ Skip, I'll type my address")
        assert removed_keyboard("no pin") and "Type your address" in tg.last(BUYER)
        assert "Change location" in str(tg.last_markup(BUYER)) and "Cancel" in str(
            tg.last_markup(BUYER)
        )
        await tg.say(BUYER, "Bole, near Edna Mall")
        assert "Bole, near Edna Mall" in tg.last(BUYER) and "Change address" in str(
            tg.last_markup(BUYER)
        )
        await tg.press(BUYER, "Cash on delivery")
        assert "placed" in tg.texts(BUYER)[-2] and "Address saved" in tg.last(
            BUYER
        )  # remembered after the first order
        rows = await db_addresses()
        assert [(a.address, a.lat) for a in rows] == [("Bole, near Edna Mall", None)]

        # ---- second checkout: saved address offered, no location question at all
        await start_checkout()
        kb_text = str(tg.last_markup(BUYER))
        assert (
            "Where should we deliver" in tg.last(BUYER)
            and "Bole, near Edna Mall" in kb_text
            and "New address" in kb_text
            and "Cancel" in kb_text
        )
        await tg.press(BUYER, "Bole, near Edna Mall")
        assert "Bole, near Edna Mall" in tg.last(BUYER) and "Cash on delivery" in str(
            tg.last_markup(BUYER)
        )
        assert "optional" not in " ".join(
            tg.texts(BUYER)[-2:]
        )  # never asked to share a location again

        # ---- change address from the confirmation screen, then remove the saved one
        await tg.press(BUYER, "Change address")
        assert "Where should we deliver" in tg.last(BUYER)
        await tg.press(BUYER, "🗑")
        assert any(
            "Address removed" in a for a in tg.alerts()
        ) and "No saved addresses left" in " ".join(tg.texts(BUYER)[-3:])
        assert await db_addresses() == []
        assert "optional" in tg.last(BUYER)  # none left: back to the location step

        # ---- share a pin: keyboard removed, then the landmark with Change location / Cancel
        await tg.location(BUYER, 1.0, 1.0)
        assert removed_keyboard("Location received") and "landmark" in tg.last(BUYER)
        assert "remove_keyboard" not in str(tg.last_markup(BUYER))  # never asked for a pin again
        # Change location: the pin is dropped and the location step comes back
        await tg.press(BUYER, "Change location")
        assert "optional" in tg.last(BUYER)
        await tg.location(BUYER, 5.0, 5.0)
        # a second pin sent at the landmark step replaces the first one
        await tg.location(BUYER, 9.01, 38.76)
        assert removed_keyboard("Location updated") and "landmark" in tg.last(BUYER)
        await tg.say(BUYER, "Piassa, Hotel Ethiopia")
        await tg.press(BUYER, "Cash on delivery")
        assert "Address saved" in tg.last(BUYER)
        rows = await db_addresses()
        assert [(a.address, a.lat, a.lng) for a in rows] == [
            ("Piassa, Hotel Ethiopia", 9.01, 38.76)
        ]

        # ---- the saved pin travels with the next order; reusing an address does not announce "saved" again
        await start_checkout()
        assert "📍 Piassa" in str(tg.last_markup(BUYER))  # pin marker in the list
        await tg.press(BUYER, "Piassa")
        await tg.press(BUYER, "Cash on delivery")
        assert "Address saved" not in tg.last(BUYER)
        async with session_factory() as s:
            last = (await s.scalars(select(Order).order_by(Order.id.desc()))).first()
            assert (last.lat, last.lng, last.address_text) == (
                9.01,
                38.76,
                "Piassa, Hotel Ethiopia",
            )
        assert len(await db_addresses()) == 1

        # ---- typing an address while the location keyboard is showing also clears the keyboard
        await start_checkout()
        await tg.press(BUYER, "New address")
        assert "optional" in tg.last(BUYER)
        await tg.say(BUYER, "Mexico Square, 2nd floor")
        noted = tg.texts(BUYER)[-2]
        assert "Address noted" in noted and "Mexico Square" in tg.last(BUYER)
        prev = [
            d
            for n, d in tg.session.calls
            if n == "SendMessage"
            and d.get("chat_id") == BUYER
            and "Address noted" in (d.get("text") or "")
        ][-1]
        assert prev["reply_markup"].get("remove_keyboard") is True
        await tg.press(BUYER, "Cancel")  # cancel from the confirmation screen
        assert "Cancelled" in tg.last(BUYER)
        assert len(await db_addresses()) == 1  # a cancelled checkout saves nothing

        # ---- cancel from the landmark step (after a pin) with the inline button
        await start_checkout()
        await tg.press(BUYER, "New address")
        await tg.location(BUYER, 9.0, 38.7)
        await tg.press(BUYER, "Cancel")
        assert "Cancelled" in tg.last(BUYER) and "🛒 Cart" in str(tg.last_markup(BUYER))
        await tg.say(BUYER, "Some text")  # no checkout step is waiting any more
        assert len(await db_addresses()) == 1
    finally:
        await engine.dispose()
