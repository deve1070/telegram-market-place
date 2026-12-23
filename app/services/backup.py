"""Daily database backup: pg_dump, compressed, sent as a file to the Telegram chat in BACKUP_CHAT_ID.

Off unless BACKUP_CHAT_ID is set, because the dump holds buyers' names, phones and addresses."""

import asyncio
import gzip
import logging

from aiogram import Bot
from aiogram.types import BufferedInputFile

from app.core.config import settings
from app.core.db import session_factory
from app.services import jobs

log = logging.getLogger(__name__)
BACKUP_HOUR_UTC = 0  # 03:00 in Addis Ababa: the quietest time
TELEGRAM_FILE_LIMIT = 50 * 1024 * 1024  # bots can send files up to 50 MB


def libpq_url(url: str) -> str:
    """pg_dump understands postgresql://, not SQLAlchemy's postgresql+asyncpg://."""
    return url.replace("postgresql+asyncpg://", "postgresql://", 1)


async def make_dump() -> bytes:
    proc = await asyncio.create_subprocess_exec(
        "pg_dump", "--no-owner", "--no-privileges", libpq_url(settings.database_url),
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    out, err = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"pg_dump failed: {err.decode(errors='replace')[:300]}")
    return gzip.compress(out)


async def daily_backup(bot: Bot) -> None:
    if not settings.backup_chat_id:
        return
    now = jobs.utcnow()
    async with session_factory() as s:
        if not await jobs.claim(s, "backup", jobs.daily_slot(now, BACKUP_HOUR_UTC), now):
            return
        await s.commit()  # claimed: a failure below is reported, not retried every minute
    name = f"market-{now:%Y-%m-%d}.sql.gz"
    try:
        data = await make_dump()
    except Exception as e:
        log.exception("backup failed")
        await bot.send_message(settings.backup_chat_id, f"⚠️ Database backup failed: {str(e)[:300]}")
        return
    if len(data) > TELEGRAM_FILE_LIMIT:
        await bot.send_message(
            settings.backup_chat_id,
            f"⚠️ Database backup is {len(data) // 1024 // 1024} MB, above Telegram's 50 MB limit for bots. "
            "Set up another backup destination.",
        )
        return
    await bot.send_document(
        settings.backup_chat_id,
        BufferedInputFile(data, filename=name),
        caption=f"🗄 Daily database backup ({len(data) // 1024} KB). Restore: gunzip -c {name} | psql <database url>",
    )
