"""Product search (app/services/search.py): typos, Ge'ez and Latin letters, same-meaning words, price limits in the
text, every word before any word, ranking, and what buyers may not see. Also the stored search text staying in
step with the product."""

import asyncio
import os
from decimal import Decimal

import pytest

from app.core import searchtext

URL = os.environ.get("TEST_DATABASE_URL")


def test_text_preparation():
    assert searchtext.transliterate("ሻማ") == "shama"
    assert searchtext.transliterate("ላፕቶፕ") == "laptop"
    assert searchtext.indexed("Samsung A14, 128GB። ስልክ") == "samsung a14 128gb ስልክ slk"
    q = searchtext.parse("phone under 10,000 birr")
    assert (q.words, q.max_price, q.min_price) == (["phone"], Decimal("10000"), None)
    q = searchtext.parse("ከ5000 ብር በታች ጫማ")
    assert (q.words, q.max_price) == (["ጫማ"], Decimal("5000"))
    q = searchtext.parse("ስልክ ከ2000 በላይ")
    assert (q.words, q.min_price) == (["ስልክ"], Decimal("2000"))
    assert "ስልክ" in searchtext.alternatives("phone") and "slk" in searchtext.alternatives("phone")
    # an Amharic word typed in Latin letters finds its English synonyms too
    assert {"shoe", "ጫማ"} <= set(searchtext.alternatives("chama"))
    assert "coffee" in searchtext.alternatives("buna")


@pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
def test_search():
    asyncio.run(_run())


async def _run():
    from sqlalchemy import select

    from app.bot.main import prepare_database
    from app.core.db import session_factory
    from app.models import Category, Product, Shop, User
    from app.services import search
    from tests.factories import make_product, reset_database

    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        a = User(telegram_id=9601, name="A", language="en")
        b = User(telegram_id=9602, name="B", language="en")
        c = User(telegram_id=9603, name="C", language="en")
        s.add_all([a, b, c])
        await s.flush()
        shop_a = Shop(owner_id=a.id, slug="sa", name="A", phone="+251911000001", city="X", status="active")
        shop_b = Shop(owner_id=b.id, slug="sb", name="B", phone="+251911000002", city="X", status="active")
        closed = Shop(owner_id=c.id, slug="sc", name="C", phone="+251911000003", city="X", status="suspended")
        s.add_all([shop_a, shop_b, closed])
        await s.flush()
        cat = await s.scalar(select(Category.id).limit(1))
        s.add_all([
            make_product(shop_id=shop_a.id, title="Samsung Galaxy A14", brand="Samsung", price=12000, stock=3,
                         description="Clean phone, 128GB"),
            make_product(shop_id=shop_a.id, title="ሻማ የአበባ", price=300, stock=5),
            make_product(shop_id=shop_b.id, title="Leather shoes", price=2500, stock=2,
                         attributes={"Color": "Brown"}),
            make_product(shop_id=shop_b.id, title="ጫማ ለሴቶች", price=1800, stock=2),
            make_product(shop_id=shop_b.id, title="Red phone case", price=400, stock=9),
            make_product(shop_id=shop_a.id, title="Hidden shoes", price=100, stock=1, status="hidden"),
            make_product(shop_id=closed.id, title="Closed shop shoes", price=100, stock=1),
            make_product(shop_id=shop_b.id, title="Plain item", price=50, stock=1, category_id=cat),
        ])
        await s.commit()

    async def titles(text, **kw):
        async with session_factory() as s:
            return [p.title for p, _shop in (await search.find(s, text, **kw)).items]

    # typo, brand, words in the description
    assert (await titles("samsng"))[0] == "Samsung Galaxy A14"
    assert "Samsung Galaxy A14" in await titles("128gb")
    # Latin letters find Ge'ez, and Ge'ez finds Ge'ez
    assert await titles("shama") == ["ሻማ የአበባ"]
    assert await titles("ሻማ") == ["ሻማ የአበባ"]
    # same meaning across languages; hidden products and closed shops are left out for buyers
    found = await titles("shoes")
    assert set(found) == {"Leather shoes", "ጫማ ለሴቶች"}
    # the Amharic word typed in Latin letters finds the English and the Ge'ez product
    assert set(await titles("chama")) == {"Leather shoes", "ጫማ ለሴቶች"}
    # price limits in the text
    assert await titles("shoes under 2000") == ["ጫማ ለሴቶች"]
    assert await titles("ጫማ ከ2000 በላይ") == ["Leather shoes"]
    # every word first: "red phone" is the case, not the Samsung
    assert await titles("red phone") == ["Red phone case"]
    # with no product having every word, any word is enough
    assert set(await titles("brown samsung")) == {"Leather shoes", "Samsung Galaxy A14"}
    # one shop only; the seller's own list includes hidden products
    assert set(await titles("shoes", shop_id=shop_b.id)) == {"Leather shoes", "ጫማ ለሴቶች"}
    assert "Hidden shoes" in await titles("shoes", shop_id=shop_a.id, public=False)
    assert "Hidden shoes" not in await titles("shoes", shop_id=shop_a.id)
    # no words: newest first, with paging
    async with session_factory() as s:
        first = await search.find(s, "", shop_id=shop_b.id, size=2)
        assert len(first.items) == 2 and first.more
        assert first.items[0][0].title == "Plain item"
    # category names are part of the stored text
    async with session_factory() as s:
        category = await s.get(Category, cat)
    assert "Plain item" in await titles(category.name_en)

    # the stored text follows edits on every saving path
    async with session_factory() as s:
        prod = await s.scalar(select(Product).where(Product.title == "Plain item"))
        prod.title = "Wooden table"
        await s.commit()
    assert await titles("wooden") == ["Wooden table"]
    assert await titles("plain item") == []

    # searches that found nothing: counted per shop and for all shops, shown in the seller's weekly summary
    from datetime import datetime

    from app.services import insights

    async with session_factory() as s:
        for _ in range(3):
            await search.find(s, "AirPods pro!", shop_id=shop_a.id, record_miss=True)
            await search.find(s, "drone", record_miss=True)
        await search.find(s, "drone", record_miss=True, page=1)  # later pages are not a new search
        await search.find(s, "airpods", shop_id=shop_a.id)  # not recorded unless asked (inline mode)
        await search.find(s, "samsung", shop_id=shop_a.id, record_miss=True)  # found something
        await s.commit()
    async with session_factory() as s:
        assert await search.top_misses(s, shop_a.id) == [("airpods pro", 3)]
        assert await search.top_misses(s, None) == [("drone", 3)]
        assert await search.top_misses(s, shop_b.id) == []
        shop = await s.get(Shop, shop_a.id)
        text = await insights.summary_text(s, shop, datetime.utcnow(), "en")
    assert "Searched in your shop, found nothing" in text and "• airpods pro: 3" in text
    assert "Searched in all shops, found nothing" in text and "• drone: 3" in text
