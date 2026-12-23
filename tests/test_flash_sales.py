"""Flash sales: the seller sets an end time in local time; the app and channel posts show it; when it passes the
background task gives the old prices back."""

import asyncio
import os
from datetime import timedelta

import pytest
from aiohttp.test_utils import TestClient, TestServer

from tests.test_webapp import make_init_data

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
OWNER, BUYER = 9901, 9902


def test_flash_sales():
    asyncio.run(_run())


async def _run():
    from app.bot import main, server
    from app.bot.main import prepare_database
    from app.core import localtime
    from app.core.db import engine, session_factory
    from app.models import Product, Shop, User
    from app.services import channels, social_proof
    from tests.factories import make_product, on_plan, reset_database
    from tests.harness import Tg

    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        owner = User(telegram_id=OWNER, name="Owner", language="en")
        s.add_all([owner, User(telegram_id=BUYER, name="B", language="en")])
        await s.flush()
        free = Shop(owner_id=owner.id, slug="fs", name="Flash Shop", phone="+251911223344", city="A", status="active")
        s.add(on_plan(free, "basic"))
        await s.flush()
        p = make_product(shop_id=free.id, title="Kettle", price=1000, stock=5)
        s.add(p)
        await s.commit()
        pid, vid = p.id, p.variants[0].id

    tg = Tg()
    app = server.create_app(tg.bot, tg.dp, secret="s" * 20, path="/webhook/" + "s" * 20)
    client = TestClient(TestServer(app))
    await client.start_server()

    async def call(method, path, uid, body=None):
        r = await client.request(method, path, json=body, headers={"X-Telegram-Init-Data": make_init_data(uid)})
        return r.status, await r.json()

    local = lambda d: localtime.to_local(localtime.utcnow() + d).strftime("%Y-%m-%dT%H:%M")  # noqa: E731
    try:
        row = {"values": {}, "price": "800", "compare_at": "1000", "stock": "5", "sku": "", "active": True}
        # no old price: there's nothing to go back to
        st, d = await call("PATCH", f"/api/seller/products/{pid}", OWNER,
                           {"variants": [{**row, "compare_at": "", "price": "1000"}], "sale_ends_at": local(timedelta(hours=2))})
        assert (st, d["error"]) == (400, "sale_ends_at")
        for bad in (local(-timedelta(hours=1)), local(timedelta(days=31)), "tomorrow"):
            st, d = await call("PATCH", f"/api/seller/products/{pid}", OWNER, {"variants": [row], "sale_ends_at": bad})
            assert (st, d["error"]) == (400, "sale_ends_at"), bad
        ends = local(timedelta(hours=2))
        st, d = await call("PATCH", f"/api/seller/products/{pid}", OWNER, {"variants": [row], "sale_ends_at": ends})
        assert st == 200 and d["product"]["sale_ends_at"] == ends  # given back in local time

        shown = f"{ends[8:10]}/{ends[5:7]} {ends[11:16]}"  # "25/12 20:00"
        st, d = await call("GET", f"/api/products/{pid}", BUYER)
        assert d["product"]["sale_ends"] == shown and d["product"]["price"] == 800.0
        async with session_factory() as s:
            p = await s.get(Product, pid)
            shop = await s.get(Shop, p.shop_id)
            assert f"⏰ Sale ends {shown}" in channels.render(p, shop, "en", "testbot", social_proof.Facts())[0]
        await tg.say(BUYER, f"/start p_{pid}")
        assert f"⏰ Sale ends {shown}" in tg.last(BUYER)

        # ---- time passes: the background task restores the price
        async with session_factory() as s:
            p = await s.get(Product, pid)
            p.sale_ends_at = localtime.utcnow() - timedelta(minutes=1)
            await s.commit()
        await main.end_flash_sales(tg.bot)
        async with session_factory() as s:
            p = await s.get(Product, pid)
            v = p.variants[0]
            assert (v.id, v.price, v.compare_at_price, p.sale_ends_at) == (vid, 1000, None, None)

        # ---- removing the old price ends the sale timer too
        await call("PATCH", f"/api/seller/products/{pid}", OWNER, {"variants": [row], "sale_ends_at": ends})
        st, d = await call("PATCH", f"/api/seller/products/{pid}", OWNER, {"variants": [{**row, "compare_at": ""}]})
        assert d["product"]["sale_ends_at"] is None
    finally:
        await client.close()
        await engine.dispose()
