"""Daily backup: off without BACKUP_CHAT_ID; once per day (also across restarts); failures and files too large for
Telegram are reported instead of sent. pg_dump itself is replaced here; the image check runs the real one."""

import asyncio
import os
from datetime import datetime

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")


def test_daily_backup(monkeypatch):
    asyncio.run(_run(monkeypatch))


async def _run(monkeypatch):
    from app.core.config import settings
    from app.core.db import engine
    from app.services import backup, jobs
    from tests.factories import reset_database
    from tests.harness import Tg

    await reset_database()
    tg = Tg()
    clock = {"now": datetime(2026, 12, 23, 0, 30)}  # just after the 00:00 UTC slot
    monkeypatch.setattr(jobs, "utcnow", lambda: clock["now"])
    dump = {"data": b"x" * 2048, "fail": None}

    async def fake_dump():
        if dump["fail"]:
            raise RuntimeError(dump["fail"])
        return dump["data"]

    monkeypatch.setattr(backup, "make_dump", fake_dump)
    try:
        monkeypatch.setattr(settings, "backup_chat_id", None)
        await backup.daily_backup(tg.bot)
        assert tg.sent("SendDocument") == []  # off

        monkeypatch.setattr(settings, "backup_chat_id", 777)
        await backup.daily_backup(tg.bot)
        await backup.daily_backup(tg.bot)  # a minute later: already done today
        docs = tg.sent("SendDocument")
        assert len(docs) == 1 and docs[0]["chat_id"] == 777 and "Daily database backup" in docs[0]["caption"]

        clock["now"] = datetime(2026, 12, 23, 23, 59)
        await backup.daily_backup(tg.bot)
        assert len(tg.sent("SendDocument")) == 1  # same day
        clock["now"] = datetime(2026, 12, 24, 0, 1)
        dump["fail"] = "connection refused"
        await backup.daily_backup(tg.bot)
        assert "backup failed: connection refused" in tg.last(777)  # reported once, not retried every minute
        await backup.daily_backup(tg.bot)
        assert sum("backup failed" in x for x in tg.texts(777)) == 1

        clock["now"] = datetime(2026, 12, 25, 0, 1)
        dump["fail"], dump["data"] = None, b"x" * (backup.TELEGRAM_FILE_LIMIT + 1)
        await backup.daily_backup(tg.bot)
        assert "above Telegram's 50 MB limit" in tg.last(777) and len(tg.sent("SendDocument")) == 1
    finally:
        await engine.dispose()


def test_slots():
    from app.services.jobs import daily_slot, weekly_slot

    assert daily_slot(datetime(2026, 12, 23, 5, 0), 6) == datetime(2026, 12, 22, 6, 0)
    assert daily_slot(datetime(2026, 12, 23, 6, 0), 6) == datetime(2026, 12, 23, 6, 0)
    # 2026-12-23 is a Wednesday; the latest Monday 06:00 is 2026-12-21
    assert weekly_slot(datetime(2026, 12, 23, 12, 0), 0, 6) == datetime(2026, 12, 21, 6, 0)
    assert weekly_slot(datetime(2026, 12, 21, 5, 0), 0, 6) == datetime(2026, 12, 14, 6, 0)


def test_railway_settings():
    from app.core.config import Settings
    from app.services.backup import libpq_url

    env = {"BOT_TOKEN": "1:t", "PORT": "9123", "DATABASE_URL": "postgres://u:p@h:5432/db",
           "RAILWAY_PUBLIC_DOMAIN": "shop.up.railway.app", "BACKUP_CHAT_ID": ""}
    s = Settings(_env_file=None, **{k.lower(): v for k, v in env.items() if k != "PORT"}, PORT="9123")
    assert s.web_port == 9123
    assert s.database_url == "postgresql+asyncpg://u:p@h:5432/db"
    assert libpq_url(s.database_url) == "postgresql://u:p@h:5432/db"
    assert s.webhook_base_url == "https://shop.up.railway.app" and s.webapp_url == "https://shop.up.railway.app/app"
    assert s.backup_chat_id is None
    own = Settings(_env_file=None, bot_token="1:t", webhook_base_url="https://my.domain", railway_public_domain="x.up.railway.app")
    assert own.webhook_base_url == "https://my.domain"  # an explicit address wins
