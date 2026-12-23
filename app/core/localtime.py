"""Local time for sellers and buyers: Ethiopia (and Eritrea) are UTC+3 all year, without daylight saving time.
The database keeps naive UTC datetimes; these convert at the edges, where people read or type times."""

from datetime import datetime, timedelta, timezone

EAT = timezone(timedelta(hours=3))


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def to_local(utc_naive: datetime) -> datetime:
    """Naive UTC (as stored) -> naive local time."""
    return utc_naive + timedelta(hours=3)


def from_local(local_naive: datetime) -> datetime:
    """Naive local time (as typed) -> naive UTC (as stored)."""
    return local_naive - timedelta(hours=3)


def local_midnight_utc() -> datetime:
    """The start of today in local time, as naive UTC."""
    return from_local(to_local(utcnow()).replace(hour=0, minute=0, second=0, microsecond=0))


def short(utc_naive: datetime) -> str:
    """"25/12 20:00" in local time: digits only, the same in every language."""
    return to_local(utc_naive).strftime("%d/%m %H:%M")
