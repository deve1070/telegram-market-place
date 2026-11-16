"""Startup order: the database setup (`on_start`) finishes before the background loop runs and before the dispatcher's
own startup (which registers the webhook), so neither ever sees a database that is still being migrated."""

import asyncio

from aiohttp.test_utils import TestServer


def test_database_setup_finishes_before_background_and_webhook():
    asyncio.run(_run())


async def _run():
    from app.bot import server
    from tests.harness import Tg

    events = []

    async def on_start():
        events.append("setup begins")
        await asyncio.sleep(0.05)  # a slow migration
        events.append("setup done")

    async def background(_bot):
        events.append("background runs")

    tg = Tg()
    tg.dp.startup.register(lambda: events.append("dispatcher startup"))
    app = server.create_app(tg.bot, tg.dp, secret="s" * 20, path="/webhook/x", on_start=on_start, background=background)
    srv = TestServer(app)
    await srv.start_server()
    await asyncio.sleep(0)  # let the background task take its first step
    try:
        assert events[:2] == ["setup begins", "setup done"]
        assert set(events[2:]) == {"background runs", "dispatcher startup"}
    finally:
        await srv.close()
