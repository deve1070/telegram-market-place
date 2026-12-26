"""Search by typing in the chat (app/bot/handlers/search.py): all shops when no shop is open, the open shop first
with "Search all shops", nothing found, paging, opening a result, and text during a step not taken as a search."""

import asyncio
import os

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
OWNER_A, OWNER_B, BUYER = 9701, 9702, 9703


def test_chat_search():
    asyncio.run(_run())


async def _run():
    from aiogram.fsm.storage.base import StorageKey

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
        buyer = User(telegram_id=BUYER, name="Buyer", language="en")
        s.add_all([a, b, buyer])
        await s.flush()
        shop_a = Shop(owner_id=a.id, slug="sa", name="Phones A", phone="+251911000011", city="X", status="active")
        shop_b = Shop(owner_id=b.id, slug="sb", name="Gadgets B", phone="+251911000012", city="X", status="active")
        s.add_all([shop_a, shop_b])
        await s.flush()
        galaxy = make_product(shop_id=shop_a.id, title="Samsung Galaxy A14", price=12000, stock=3,
                              photos=[ProductPhoto(file_id="GAL1")])
        s.add(galaxy)
        s.add(make_product(shop_id=shop_b.id, title="Samsung charger", price=600, stock=4))
        s.add_all([make_product(shop_id=shop_b.id, title=f"Phone case {i}", price=100 + i, stock=1)
                   for i in range(10)])
        await s.commit()
        galaxy_id, shop_b_id = galaxy.id, shop_b.id

    tg = Tg()
    try:
        # no shop open: every shop, the shop's name on each button
        await tg.say(BUYER, "samsng")
        assert "in all shops" in tg.last(BUYER)
        buttons = [b["text"] for b in tg._buttons(tg.last_call(BUYER))]
        assert any(b.startswith("Samsung Galaxy A14 · 12,000.00 ETB · Phones A") for b in buttons)
        assert any("Samsung charger" in b and "Gadgets B" in b for b in buttons)
        assert not any("Search all shops" in b for b in buttons)

        # a result opens the full product card
        await tg.click(BUYER, f"sv:{galaxy_id}")
        card = tg.last_call(BUYER, "SendPhoto")
        assert card["photo"] == "GAL1" and "Samsung Galaxy A14" in card["caption"]

        # inside a shop: that shop only, then all shops on request
        await tg.click(BUYER, f"shop:{shop_b_id}")
        await tg.say(BUYER, "samsung")
        assert "in <b>Gadgets B</b>" in tg.last(BUYER)
        buttons = [b["text"] for b in tg._buttons(tg.last_call(BUYER))]
        assert any("Samsung charger" in b and "Gadgets B" not in b for b in buttons)
        assert not any("Galaxy" in b for b in buttons)
        await tg.press(BUYER, "Search all shops")
        assert "in all shops" in tg.last(BUYER)
        assert any("Galaxy" in b["text"] for b in tg._buttons(tg.last_call(BUYER)))

        # nothing found in the shop: the button to search everywhere is still offered
        await tg.say(BUYER, "xylophone")
        assert "Nothing found" in tg.last(BUYER) and tg.find_button(BUYER, "Search all shops") == "sq:0:0"

        # paging: 8 results, then "More" edits the same message
        await tg.say(BUYER, "phone case")
        assert len(tg._buttons(tg.last_call(BUYER))) == 8 + 2  # results, More, Search all shops
        await tg.press(BUYER, "More results")
        page2 = tg.last_call(BUYER, "EditMessageText")
        assert len([b for b in tg._buttons(page2) if b["callback_data"].startswith("sv:")]) == 2

        # text typed while a step waits for an answer is not a search
        before = len(tg.texts(BUYER))
        await tg.dp.storage.set_state(StorageKey(bot_id=tg.bot.id, chat_id=BUYER, user_id=BUYER), "Checkout:code")
        await tg.say(BUYER, "samsung")
        assert not any("Results for" in x for x in tg.texts(BUYER)[before:])

        # an expired search (conversation data gone) says so
        await tg.dp.storage.set_state(StorageKey(bot_id=tg.bot.id, chat_id=BUYER, user_id=BUYER), None)
        await tg.dp.storage.set_data(StorageKey(bot_id=tg.bot.id, chat_id=BUYER, user_id=BUYER), {})
        await tg.click(BUYER, "sq:0:1")
        assert "expired" in tg.alerts()[-1]
    finally:
        await tg.bot.session.close()
        await engine.dispose()
