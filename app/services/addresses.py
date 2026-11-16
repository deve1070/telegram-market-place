"""Remembered delivery addresses: at most MAX_SAVED per buyer, the most recently used one is the default."""

import re
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SavedAddress, User

MAX_SAVED = 5


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _key(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def valid_pin(lat, lng) -> bool:
    return (
        isinstance(lat, (int, float))
        and isinstance(lng, (int, float))
        and -90 <= lat <= 90
        and -180 <= lng <= 180
    )


async def list_addresses(session: AsyncSession, user_id: int) -> list[SavedAddress]:
    return list(
        (
            await session.scalars(
                select(SavedAddress)
                .where(SavedAddress.user_id == user_id)
                .order_by(
                    SavedAddress.is_default.desc(),
                    SavedAddress.used_at.desc(),
                    SavedAddress.id.desc(),
                )
            )
        ).all()
    )


async def get_address(
    session: AsyncSession, user: User, address_id: int
) -> SavedAddress | None:
    a = await session.get(SavedAddress, address_id)
    return a if a and a.user_id == user.id else None


async def save_address(
    session: AsyncSession,
    user: User,
    address: str,
    lat: float | None = None,
    lng: float | None = None,
) -> tuple[SavedAddress | None, bool]:
    """Remember this address (or refresh it when the same text was saved before). Returns (row, created).
    The same text is the same address: a new pin replaces the old one, but a missing pin never erases a saved pin."""
    text = (address or "").strip()[:300]
    if not text:
        return None, False
    pin = valid_pin(lat, lng)
    rows = await list_addresses(session, user.id)
    for r in rows:
        r.is_default = False
    existing = next((r for r in rows if _key(r.address) == _key(text)), None)
    if existing:
        existing.used_at, existing.is_default = _now(), True
        if pin:
            existing.lat, existing.lng = lat, lng
        return existing, False
    row = SavedAddress(
        user_id=user.id,
        address=text,
        lat=lat if pin else None,
        lng=lng if pin else None,
        is_default=True,
        used_at=_now(),
    )
    session.add(row)
    await session.flush()
    others = [r for r in rows]
    while len(others) + 1 > MAX_SAVED:  # forget the least recently used one
        oldest = min(others, key=lambda r: (r.used_at, r.id))
        await session.delete(oldest)
        others.remove(oldest)
    return row, True


async def delete_address(session: AsyncSession, user: User, address_id: int) -> bool:
    a = await get_address(session, user, address_id)
    if not a:
        return False
    was_default = a.is_default
    await session.delete(a)
    await session.flush()
    if was_default:  # promote the most recently used remaining one
        rest = await list_addresses(session, user.id)
        if rest:
            rest[0].is_default = True
    return True
