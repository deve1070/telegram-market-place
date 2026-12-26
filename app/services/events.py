"""Buyer events: who viewed or carted which product, when (docs/dev_plans/search_and_recommendations.md, phase 4).
Recorded now so that later recommendations have a history to learn from; a history cannot be collected afterwards.

For PERSONAL_DAYS an event names the buyer. After that the buyer is removed and replaced by a visit number: a random
number shared by one buyer's events of one calendar day (UTC). What was looked at together stays usable for
recommendations; which person did it, and their history across days, does not."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ProductEvent

KINDS = ("view", "cart")
PERSONAL_DAYS = 180


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def record(session: AsyncSession, user_id: int, product_id: int, kind: str) -> None:
    assert kind in KINDS, kind
    session.add(ProductEvent(user_id=user_id, product_id=product_id, kind=kind, created_at=_now()))


async def anonymize_old(session: AsyncSession) -> None:
    """Replace the buyer of events older than PERSONAL_DAYS by a random visit number per buyer and day."""
    await session.execute(text("""
        WITH visits AS (
            SELECT user_id, day, (random() * 9e15)::bigint AS visit
            FROM (SELECT DISTINCT user_id, created_at::date AS day FROM product_events
                  WHERE user_id IS NOT NULL AND created_at < :cutoff) AS buyer_days
        )
        UPDATE product_events e SET visit = v.visit, user_id = NULL
        FROM visits v
        WHERE e.user_id = v.user_id AND e.created_at::date = v.day AND e.created_at < :cutoff
    """), {"cutoff": _now() - timedelta(days=PERSONAL_DAYS)})
