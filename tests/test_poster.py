"""The shop's QR code: sent by the bot with the share link, and the printable /poster/<slug> page."""

import asyncio
import os

import pytest
from aiohttp.test_utils import TestClient, TestServer

URL = os.environ.get("TEST_DATABASE_URL")
OWNER = 9501


def test_qr_codes():
    from app.services import poster

    png = poster.qr_png("https://t.me/testbot?start=shop_abc")
    width = int.from_bytes(png[16:20], "big")  # from the PNG header
    assert png.startswith(b"\x89PNG\r\n\x1a\n") and 700 <= width <= 1200
    svg = poster.qr_svg("https://t.me/testbot?start=shop_abc")
    assert svg.startswith("<svg") and 'class="qr"' in svg and "<?xml" not in svg


@pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
def test_poster():
    asyncio.run(_run())


async def _run():
    from app.bot import server
    from app.bot.main import prepare_database
    from app.core.config import settings
    from app.core.db import engine, session_factory
    from app.models import Shop, User
    from tests.factories import reset_database
    from tests.harness import Tg

    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        owner = User(telegram_id=OWNER, name="Owner", language="en")
        s.add(owner)
        await s.flush()
        s.add(Shop(owner_id=owner.id, slug="habesha", name="Habesha <Crafts>", phone="+251911223344", city="Hawassa",
                   status="active"))
        s.add(Shop(owner_id=owner.id, slug="waiting", name="Waiting", phone="+251911223355", city="A", status="pending"))
        await s.commit()

    tg = Tg()
    app = server.create_app(tg.bot, tg.dp, secret="s" * 20, path="/webhook/" + "s" * 20)
    client = TestClient(TestServer(app))
    await client.start_server()
    try:
        await tg.say(OWNER, "🏪 Sell / My shop")
        await tg.press(OWNER, "Share my shop link")
        name, photo = [c for c in tg.session.calls if c[0] == "SendPhoto"][-1]
        assert "https://t.me/testbot?start=shop_habesha" in photo["caption"] and "QR code" in photo["caption"]
        button = photo["reply_markup"]["inline_keyboard"][0][0]
        assert button["url"] == f"{settings.public_url}/poster/habesha"

        r = await client.get("/poster/habesha")
        page = await r.text()
        assert r.status == 200 and "<svg" in page and "Habesha &lt;Crafts&gt;" in page and "Hawassa" in page
        assert "Scan to order on Telegram" in page and "በቴሌግራም ለማዘዝ ይቃኙ" in page
        assert "https://t.me/testbot?start=shop_habesha" in page
        assert (await client.get("/poster/waiting")).status == 404  # not approved yet
        assert (await client.get("/poster/nope")).status == 404
    finally:
        await client.close()
        await engine.dispose()
