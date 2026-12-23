"""Featured placement bought on its own: offered on the plan screen (not to shops whose plan already has it), paid
like a plan, approved by an admin, extended when bought again, and listed first."""

import asyncio
import os
from datetime import timedelta

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
OWNER, PRO_OWNER, ADMIN = 9401, 9402, 9001


def test_boost(monkeypatch):
    asyncio.run(_run(monkeypatch))


async def _run(monkeypatch):
    from sqlalchemy import select

    from app.bot.main import prepare_database
    from app.core.config import settings
    from app.core.db import engine, session_factory
    from app.models import Shop, SubscriptionInvoice, User
    from app.services import plans
    from app.services.payments import utcnow
    from tests.factories import on_plan, reset_database
    from tests.harness import Tg

    monkeypatch.setattr(settings, "platform_accounts", "other|1000123456789|Abebe Kebede|Awash Bank")
    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        owner, pro_owner = User(telegram_id=OWNER, name="O", language="en"), User(telegram_id=PRO_OWNER, name="P", language="en")
        s.add_all([owner, pro_owner])
        await s.flush()
        shop = on_plan(Shop(owner_id=owner.id, slug="bo", name="Boost Shop", phone="+251911223344", city="A", status="active"), "basic")
        pro = on_plan(Shop(owner_id=pro_owner.id, slug="pr", name="Pro Shop", phone="+251911223355", city="A", status="active"), "pro")
        s.add_all([shop, pro])
        await s.commit()
        shop_id, pro_id = shop.id, pro.id

    tg = Tg()
    try:
        # ---- a Pro shop is already listed first: no offer
        await tg.say(PRO_OWNER, "🏪 Sell / My shop")
        await tg.press(PRO_OWNER, "My plan")
        assert "Featured placement" not in tg.last(PRO_OWNER) and not tg.find_button(PRO_OWNER, "Featured 7 days")

        # ---- a Basic shop buys 7 days
        await tg.say(OWNER, "🏪 Sell / My shop")
        await tg.press(OWNER, "My plan")
        assert "listed first in the shop directory for 7 days, for 200.00 ETB" in tg.last(OWNER)
        await tg.press(OWNER, "Featured 7 days — 200.00 ETB")
        assert "for <b>featured placement</b> (7 days)" in tg.last(OWNER) and "200.00 ETB" in tg.last(OWNER)
        await tg.say(OWNER, "FT12345678AB")  # no automatic check for this bank: an admin decides
        assert "an admin will confirm" in tg.last(OWNER)
        assert "Featured placement, 7 days · expected 200.00 ETB" in tg.last(ADMIN)
        await tg.press(ADMIN, "Approve")
        assert "listed first until" in tg.last(OWNER)
        async with session_factory() as s:
            shop = await s.get(Shop, shop_id)
            first_end = shop.featured_until
            assert first_end - utcnow() > timedelta(days=6, hours=23) and shop.plan_key == "basic"
            assert await plans.featured_ids(s) == {shop_id, pro_id}
            inv = (await s.scalars(select(SubscriptionInvoice))).one()
            assert (inv.kind, inv.plan_key, inv.amount, inv.days, inv.status) == ("boost", "", 200, 7, "paid")

            # ---- buying again adds the days to the running placement; the plan screen shows the end
            again = SubscriptionInvoice(shop_id=shop_id, kind="boost", plan_key="", amount=200, days=7,
                                        provider="other", account_number="1", holder_name="X")
            s.add(again)
            await s.flush()
            assert await plans.invoice_paid(s, again) is None  # no referral reward for placement
            assert shop.featured_until == first_end + timedelta(days=7)

            # ---- once it ends the shop is no longer listed first
            shop.featured_until = utcnow() - timedelta(minutes=1)
            await s.commit()
            assert await plans.featured_ids(s) == {pro_id}
        monkeypatch.setattr(settings, "boost_price", 0)  # switched off: not offered
        await tg.press(OWNER, "My plan")
        assert "Featured placement" not in tg.last(OWNER)
    finally:
        await engine.dispose()
