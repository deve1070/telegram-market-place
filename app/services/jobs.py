"""Scheduled jobs: "has this job run since its latest slot began?". A slot is e.g. "today 00:00 UTC" for a daily job.
The job's row is locked while deciding, so two bot processes can't both run it."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import JobRun


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def daily_slot(now: datetime, hour_utc: int) -> datetime:
    """The most recent moment it was hour_utc:00 UTC."""
    slot = now.replace(hour=hour_utc, minute=0, second=0, microsecond=0)
    return slot if slot <= now else slot - timedelta(days=1)


def weekly_slot(now: datetime, weekday: int, hour_utc: int) -> datetime:
    """The most recent <weekday> (0 = Monday) at hour_utc:00 UTC."""
    slot = daily_slot(now, hour_utc)
    return slot - timedelta(days=(slot.weekday() - weekday) % 7)


async def claim(session: AsyncSession, name: str, slot: datetime, now: datetime | None = None) -> bool:
    """True (and the run is recorded) if the job hasn't run since `slot`. The caller commits after the work."""
    now = now or utcnow()
    run = await session.scalar(select(JobRun).where(JobRun.name == name).with_for_update())
    if run is None:
        session.add(JobRun(name=name, last_run_at=now))
        await session.flush()
        return True
    if run.last_run_at >= slot:
        return False
    run.last_run_at = now
    return True
