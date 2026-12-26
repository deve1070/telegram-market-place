"""Search by meaning and similar items (app/services/semantic.py, embeddings.py, recommend.related).

Cloudflare is replaced by fake vectors: each kind of product (bag, phone, honey) is one direction, and a text points
in the direction of the kind words it contains, so "purse" is near "Leather handbag" without sharing a letter.
Covers: which products get a vector, a meaning match merged into search, the shop and visibility filters, search
by words alone when Cloudflare fails, an edit clearing the vector, and the product card's similar items."""

import asyncio
import os

import numpy as np
import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
OWNER_A, OWNER_B, OWNER_C, BUYER = 9801, 9802, 9803, 9804

KINDS = {
    "bag": ("bag", "handbag", "backpack", "purse"),
    "phone": ("phone", "samsung", "smartphone"),
    "honey": ("honey",),
}


async def fake_embed(texts, timeout=60):
    from app.services.embeddings import _unit

    rows = [[sum(w in text.lower() for w in words) for words in KINDS.values()] for text in texts]
    return _unit(rows)


def test_semantic(monkeypatch):
    asyncio.run(_run(monkeypatch))


async def _run(monkeypatch):
    from sqlalchemy import select

    from app.bot.main import prepare_database
    from app.core.config import settings
    from app.core.db import engine, session_factory
    from app.models import Product, Shop, User
    from app.services import embeddings, search, semantic
    from tests.factories import make_product, reset_database
    from tests.harness import Tg

    await reset_database()
    await prepare_database()
    monkeypatch.setattr(settings, "cf_account_id", "acc")
    monkeypatch.setattr(settings, "cf_ai_token", "tok")
    monkeypatch.setattr(embeddings, "embed", fake_embed)
    semantic.reset()
    embeddings.reset()

    async with session_factory() as s:
        users = [User(telegram_id=t, name=str(t), language="en") for t in (OWNER_A, OWNER_B, OWNER_C)]
        s.add_all(users)
        await s.flush()
        a, b, c = (Shop(owner_id=u.id, slug=f"s{i}", name=n, phone=f"+25191100002{i}", city="X", status=st)
                   for i, (u, n, st) in enumerate(zip(users, ("Shop A", "Shop B", "Shop C"),
                                                      ("active", "active", "suspended"))))
        s.add_all([a, b, c])
        await s.flush()
        rows = {
            "Leather handbag": a, "Kids backpack": a, "Samsung A14": a, "Gift card": a,
            "Canvas bag": b, "Pure honey": b, "Travel bag": c,
        }
        products = {title: make_product(shop_id=shop.id, title=title, price=500, stock=2)
                    for title, shop in rows.items()}
        s.add_all(products.values())
        await s.commit()
        ids = {title: p.id for title, p in products.items()}
        shop_a = a.id

    def titles(page):
        return [p.title for p, _s in page.items]

    try:
        # active products of active shops get a vector; the suspended shop's do not
        async with session_factory() as s:
            assert await semantic.embed_pending(s) == 6
            await s.commit()
            assert await s.scalar(select(Product.embedding).where(Product.id == ids["Travel bag"])) is None

        async with session_factory() as s:
            # "purse" shares no letters with the bags: found by meaning only, never the suspended shop's bag
            found = titles(await search.find(s, "purse"))
            assert set(found) == {"Leather handbag", "Kids backpack", "Canvas bag"}
            assert set(titles(await search.find(s, "purse", shop_id=shop_a))) == {"Leather handbag", "Kids backpack"}
            # a word match that is also a meaning match comes first
            assert titles(await search.find(s, "handbag"))[0] == "Leather handbag"
            assert titles(await search.find(s, "zzzz")) == []

        # Cloudflare failing: the search answers by words alone
        async def failing(texts, timeout=60):
            raise embeddings.EmbeddingError("Cloudflare answered 429: daily allowance used")

        monkeypatch.setattr(embeddings, "embed", failing)
        embeddings.reset()
        async with session_factory() as s:
            assert titles(await search.find(s, "purse")) == []
            # words alone: "handbag" and "bag" are one synonym group (searchtext.SYNONYMS); "backpack" is not in it
            assert set(titles(await search.find(s, "handbag"))) == {"Leather handbag", "Canvas bag"}
            assert await semantic.embed_pending(s) == 0  # nothing pending, and no error either way
        monkeypatch.setattr(embeddings, "embed", fake_embed)

        # editing a searched field clears the vector; the next run embeds it again
        async with session_factory() as s:
            p = await s.get(Product, ids["Gift card"])
            p.title = "Gift card for a smartphone"
            await s.commit()
            assert p.embedding is None
            assert await semantic.embed_pending(s) == 1
            await s.commit()

        tg = Tg()
        try:
            await tg.say(BUYER, "/start")
            # the card: similar products of the same shop, then a button for other shops
            await tg.click(BUYER, f"sv:{ids['Leather handbag']}")
            buttons = [x["text"] for x in tg._buttons(tg.last_call(BUYER))]
            assert "🔎 Similar: Kids backpack" in buttons
            assert not any("Samsung" in x or "Gift card" in x for x in buttons)
            assert "🔎 More like this in other shops" in buttons
            await tg.press(BUYER, "More like this in other shops")
            assert "in other shops" in tg.last(BUYER)
            listed = [x["text"] for x in tg._buttons(tg.last_call(BUYER))]
            assert any(x.startswith("Canvas bag") and "Shop B" in x for x in listed)
            assert not any("Travel bag" in x or "handbag" in x for x in listed)

            # no similar product elsewhere: no button, and an old button answers with an alert
            await tg.click(BUYER, f"sv:{ids['Samsung A14']}")
            buttons = [x["text"] for x in tg._buttons(tg.last_call(BUYER))]
            assert "🔎 Similar: Gift card for a smartphone" in buttons
            assert "🔎 More like this in other shops" not in buttons
            await tg.click(BUYER, f"sm:{ids['Samsung A14']}")
            assert tg.alerts()[-1] == "No similar products in other shops right now."
        finally:
            await tg.bot.session.close()
    finally:
        semantic.reset()
        embeddings.reset()
        await engine.dispose()
