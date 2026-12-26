"""/api/site/*: what the advert website may read, behind its shared key, and the owner's switch that lists a shop."""

import asyncio
import os

import pytest
from aiohttp.test_utils import TestClient, TestServer

URL = os.environ.get("TEST_DATABASE_URL")
OWNER, OTHER, HELPER = 9601, 9602, 9603
KEY = "site-key-for-tests"


@pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
def test_site_api(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "site_api_key", KEY)
    monkeypatch.setattr(settings, "site_url", "https://market.example.com")
    asyncio.run(_run())


@pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
def test_site_off_without_key(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "site_api_key", "")
    monkeypatch.setattr(settings, "site_url", "")
    asyncio.run(_run_off())


async def _seed():
    from app.bot.main import prepare_database
    from app.core.db import session_factory
    from app.models import Category, Order, Shop, ShopMember, User
    from tests.factories import make_product, reset_database

    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        owner = User(telegram_id=OWNER, name="Owner", language="en")
        other = User(telegram_id=OTHER, name="Other", language="en")
        helper = User(telegram_id=HELPER, name="Helper", language="en")
        s.add_all([owner, other, helper])
        await s.flush()
        cat = (await s.execute(Category.__table__.select().where(Category.name_en == "Electronics"))).first()
        shop = Shop(owner_id=owner.id, slug="listed", name="Listed Shop", phone="+251911000001", city="Adama",
                    status="active", on_website=True)
        hidden = Shop(owner_id=other.id, slug="hidden", name="Hidden Shop", phone="+251911000002", city="Adama",
                      status="active", on_website=False)
        empty = Shop(owner_id=other.id, slug="empty", name="Empty Shop", phone="+251911000003", city="Bahir Dar",
                     status="active", on_website=True)
        s.add_all([shop, hidden, empty])
        await s.flush()
        s.add(ShopMember(shop_id=shop.id, user_id=helper.id, role="staff"))
        radio = make_product(500, 3, shop_id=shop.id, title="Radio", status="active", category_id=cat.id)
        draft = make_product(900, 1, shop_id=shop.id, title="Draft", status="hidden")
        secret = make_product(100, 1, shop_id=hidden.id, title="Secret", status="active")
        s.add_all([radio, draft, secret])
        await s.flush()
        s.add(Order(code="M-1", buyer_id=other.id, shop_id=shop.id, status="delivered", subtotal=500, total=500,
                    payment_method="cod", payment_status="paid", phone="+251911000009"))
        await s.commit()
        return radio.id, draft.id, secret.id, cat.id


async def _run():
    from app.bot import server
    from app.core.db import engine, session_factory
    from app.models import Shop
    from tests.harness import Tg

    radio, draft, secret, cat = await _seed()
    tg = Tg()
    app = server.create_app(tg.bot, tg.dp, secret="s" * 20, path="/webhook/" + "s" * 20)
    client = TestClient(TestServer(app))
    await client.start_server()
    h = {"X-Site-Key": KEY}

    async def get(path, status=200):
        r = await client.get(path, headers=h)
        assert r.status == status, (path, r.status, await r.text())
        return await r.json()

    try:
        assert (await client.get("/api/site/stats")).status == 401
        assert (await client.get("/api/site/stats", headers={"X-Site-Key": "wrong"})).status == 401

        assert await get("/api/site/stats") == {"shops": 3, "products": 2, "delivered": 1}
        plans = await get("/api/site/plans")
        pro = next(p for p in plans["plans"] if p["key"] == "pro")
        assert pro["products"] is None and pro["featured"] and plans["boost"] == {"price": 200, "days": 7}

        # only the switched-on shop with a visible product is listed; nothing private leaks
        d = await get("/api/site/shops?lang=am")
        assert [x["slug"] for x in d["shops"]] == ["listed"] and d["shops"][0]["products"] == 1
        assert d["cities"] == ["Adama"] and d["categories"] == [{"id": cat, "name": "ኤሌክትሮኒክስ"}]
        assert "+2519" not in str(d)
        assert (await get("/api/site/shops?city=adama"))["shops"]
        assert not (await get("/api/site/shops?city=Hawassa"))["shops"]
        assert not (await get(f"/api/site/shops?category={cat + 1}"))["shops"]
        assert (await get("/api/site/shops?q=list"))["shops"]
        await get("/api/site/shops?page=x", 400)

        shop = await get("/api/site/shops/listed")
        assert shop["shop"]["name"] == "Listed Shop" and shop["link"] == "https://t.me/testbot?start=shop_listed"
        assert "+2519" not in str(shop)
        await get("/api/site/shops/hidden", 404)
        await get("/api/site/shops/empty", 404)
        items = (await get("/api/site/shops/listed/products"))["items"]
        assert [p["id"] for p in items] == [radio] and items[0]["price"] == 500

        prod = await get(f"/api/site/products/{radio}")
        assert prod["product"]["title"] == "Radio" and prod["link"] == f"https://t.me/testbot?start=p_{radio}"
        await get(f"/api/site/products/{draft}", 404)
        await get(f"/api/site/products/{secret}", 404)
        await get("/api/site/products/abc", 404)

        assert await get("/api/site/sitemap") == {"shops": ["listed"], "products": [radio]}
        ref = await get("/api/site/referrer/hidden")  # referral links work for every active shop
        assert ref["link"] == "https://t.me/testbot?start=ref_hidden"
        await get("/api/site/referrer/nope", 404)

        # a help request reaches the admins
        r = await client.post("/api/site/notify", headers=h,
                              json={"name": "Sara", "contact": "@sara_shop", "sells": "<b>dresses</b>", "city": ""})
        assert r.status == 200
        msg = [c[1] for c in tg.session.calls if c[0] == "SendMessage" and c[1]["chat_id"] == 9001][-1]
        assert "@sara_shop" in msg["text"] and "&lt;b&gt;dresses" in msg["text"]
        r = await client.post("/api/site/notify", headers=h, json={"name": "", "contact": "@x"})
        assert r.status == 400

        # the owner switches the shop off in the chat; a helper gets no switch
        await tg.say(OWNER, "🏪 Sell / My shop")
        await tg.press(OWNER, "Share my shop link")
        photo = [c[1] for c in tg.session.calls if c[0] == "SendPhoto"][-1]
        buttons = [b for row in photo["reply_markup"]["inline_keyboard"] for b in row]
        assert any(b.get("url") == "https://market.example.com/shops/listed" for b in buttons)
        await tg.press(OWNER, "Shown on the website")
        async with session_factory() as s:
            assert (await s.execute(Shop.__table__.select().where(Shop.slug == "listed"))).first().on_website is False
        await get("/api/site/shops/listed", 404)

        await tg.say(HELPER, "🏪 Sell / My shop")
        await tg.press(HELPER, "Share my shop link")
        photo = [c[1] for c in tg.session.calls if c[0] == "SendPhoto"][-1]
        assert "website" not in str(photo["reply_markup"]).lower()
    finally:
        await client.close()
        await engine.dispose()


async def _run_off():
    from app.bot import server
    from app.core.db import engine
    from tests.harness import Tg

    await _seed()
    tg = Tg()
    app = server.create_app(tg.bot, tg.dp, secret="s" * 20, path="/webhook/" + "s" * 20)
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        assert (await client.get("/api/site/stats", headers={"X-Site-Key": ""})).status == 404
        await tg.say(OWNER, "🏪 Sell / My shop")
        await tg.press(OWNER, "Share my shop link")
        photo = [c[1] for c in tg.session.calls if c[0] == "SendPhoto"][-1]
        assert "website" not in str(photo).lower()
    finally:
        await client.close()
        await engine.dispose()
