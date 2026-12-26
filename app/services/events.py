"""Buyer events: who viewed or carted which product, when (docs/dev_plans/search_and_recommendations.md, phase 4).
Recorded now so that later recommendations have a history to learn from; a history cannot be collected afterwards."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ProductEvent

KINDS = ("view", "cart")
KEEP_DAYS = 180


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def record(session: AsyncSession, user_id: int, product_id: int, kind: str) -> None:
    assert kind in KINDS, kind
    session.add(ProductEvent(user_id=user_id, product_id=product_id, kind=kind, created_at=_now()))


async def forget_old(session: AsyncSession) -> None:
    await session.execute(delete(ProductEvent).where(ProductEvent.created_at < _now() - timedelta(days=KEEP_DAYS)))
