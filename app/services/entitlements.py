"""What a shop's plan allows right now. Depends only on the models, so any service can ask (the plans service
itself imports payments and orders, which would make a loop)."""

from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Plan, Shop


def is_paid_active(shop: Shop, now: datetime | None = None) -> bool:
    return (
        shop.plan_key != "free"
        and shop.plan_expires_at is not None
        and shop.plan_expires_at > (now or datetime.now(timezone.utc).replace(tzinfo=None))
    )


async def effective_plan(session: AsyncSession, shop: Shop) -> Plan:
    """The paid plan while it runs, otherwise Free."""
    plan = await session.get(Plan, shop.plan_key if is_paid_active(shop) else "free")
    return plan or Plan(
        key="free", name="Free", price=0, max_products=10, featured=False, max_staff=0, channel_posts_per_day=3,
        promotions=False, insights=False, broadcasts_per_week=0,
    )  # only if the plans table lost its Free row


class NotInPlan(Exception):
    """The shop's plan doesn't include this feature (or this much of it). `plan` is the shop's current plan."""

    def __init__(self, feature: str, plan: Plan, limit: int | None = None):
        super().__init__(feature)
        self.feature, self.plan, self.limit = feature, plan, limit


async def require(session: AsyncSession, shop: Shop, feature: str) -> Plan:
    """NotInPlan unless the shop's plan includes `feature` ("promotions" or "insights")."""
    plan = await effective_plan(session, shop)
    if not getattr(plan, feature):
        raise NotInPlan(feature, plan)
    return plan
