"""Shop couriers: the owner invites couriers with one-time links; a packed order is offered to every available
courier with the area and money only; the first to accept gets the buyer's details and the others' offers are
withdrawn; the courier picks up, hands back or delivers from the chat; the shop hears when nobody accepted in 5
minutes; a cancelled order's offers are withdrawn; the dashboard's "packed" offers too."""

import asyncio
import os
from datetime import timedelta

import pytest
from aiohttp.test_utils import TestClient, TestServer

from tests.test_webapp import make_init_data

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
OWNER, ABEBE, SARA, BUYER, STRANGER = 9601, 9602, 9603, 9604, 9605
BOLE = (8.9806, 38.7578)  # the shop's pickup pin
PIASSA = (9.0346, 38.7524)  # the buyer, about 6 km north


def test_couriers():
    asyncio.run(_run())


async def _run():
    from sqlalchemy import select

    from app.bot import server
    from app.bot.main import courier_no_taker, prepare_database
    from app.core.db import engine, session_factory
    from app.models import CourierOffer, Order, Shop, ShopCourier, User
    from app.services import members
    from tests.factories import make_product, reset_database
    from tests.harness import Tg

    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        owner = User(telegram_id=OWNER, name="Owner", language="en")
        s.add(owner)
        await s.flush()
        shop = Shop(owner_id=owner.id, slug="cour", name="Courier Shop", phone="+251911223344", city="Addis",
                    status="active", address="Bole, Edna Mall", pickup_lat=BOLE[0], pickup_lng=BOLE[1])
        s.add(shop)
        await s.flush()
        rug = make_product(shop_id=shop.id, title="Rug", price=2000, stock=20)
        s.add(rug)
        await s.commit()
        shop_id, rug_vid = shop.id, rug.variants[0].id

    tg = Tg()
    app = server.create_app(tg.bot, tg.dp, secret="s" * 20, path="/webhook/" + "s" * 20)
    client = TestClient(TestServer(app))
    await client.start_server()

    async def call(method, path, uid, body=None):
        r = await client.request(method, path, json=body, headers={"X-Telegram-Init-Data": make_init_data(uid)})
        return r.status, await r.json()

    async def place_order() -> tuple[int, str]:
        body = {"shop_id": shop_id, "items": [{"variant_id": rug_vid, "qty": 2}], "phone": "0922334455",
                "address": "Piassa, behind Hotel Ethiopia", "method": "cod", "lat": PIASSA[0], "lng": PIASSA[1]}
        st, d = await call("POST", "/api/checkout", BUYER, body)
        assert st == 200, d
        return d["order"]["id"], d["order"]["code"]

    async def order(oid) -> Order:
        async with session_factory() as s:
            return await s.get(Order, oid)

    def invite_token() -> str:
        link = tg.last(OWNER).split("\n")[-1]
        assert link.startswith("https://t.me/testbot?start=courier_")
        return link.split("courier_")[1]

    try:
        # ---- the owner invites two couriers; links work once and only as courier links
        await tg.say(OWNER, "/start")
        await tg.say(OWNER, "🏪 Sell / My shop")
        await tg.press(OWNER, "Couriers")
        assert "No couriers yet" in tg.last(OWNER)
        await tg.press(OWNER, "Invite a courier")
        token = invite_token()
        await tg.say(ABEBE, f"/start courier_{token}", name="Abebe")
        await tg.press(ABEBE, "English")
        assert "You are now a courier for Courier Shop" in tg.last(ABEBE)
        assert "Abebe joined Courier Shop as a courier" in tg.last(OWNER)
        await tg.say(SARA, f"/start courier_{token}", name="Sara")
        await tg.press(SARA, "English")
        assert "already used" in tg.last(SARA)
        await tg.say(SARA, f"/start staff_{token}", name="Sara")
        assert "not valid" in tg.last(SARA)  # a courier token is not a staff invite
        await tg.press(OWNER, "Invite a courier")
        await tg.say(SARA, f"/start courier_{invite_token()}", name="Sara")
        assert "You are now a courier" in tg.last(SARA)
        await tg.press(OWNER, "Invite a courier")
        await tg.say(SARA, f"/start courier_{invite_token()}", name="Sara")
        assert "already a courier for this shop" in tg.last(SARA)
        await tg.press(OWNER, "Couriers")
        assert "Abebe" in tg.last(OWNER) and "Sara" in tg.last(OWNER) and "(2 of 10)" in tg.last(OWNER)

        # ---- a packed order goes to both couriers, with area and money but no buyer details
        oid, code = await place_order()
        await tg.click(OWNER, f"ostat:{oid}:accepted")
        assert tg.find_button(OWNER, "Find a courier")
        await tg.click(OWNER, f"ostat:{oid}:packed")
        assert f"Order {code} was offered to 2 courier(s)" in tg.last(OWNER)
        for c in (ABEBE, SARA):
            offer = tg.last(c)
            assert "Delivery offer" in offer and code in offer and "Bole, Edna Mall" in offer
            assert "about 6 km from the shop" in offer and "2 item(s)" in offer and "Collect 4," in offer
            assert "922334455" not in offer and "Piassa" not in offer and "Hotel Ethiopia" not in offer

        # ---- Abebe accepts first: he gets the details, Sara's offer is withdrawn, and her late tap is refused
        sara_offer = tg.find_button(SARA, "Accept")
        await tg.press(ABEBE, "Accept", name="Abebe")
        task = tg.last(ABEBE)
        assert f"delivering order {code}" in task and "922334455" in task and "Hotel Ethiopia" in task
        assert tg.last_call(ABEBE, "SendLocation")["latitude"] == PIASSA[0]
        assert f"Order {code}: another courier took it" in tg.last(SARA)
        await tg.click(SARA, sara_offer, name="Sara")
        assert "Another courier was faster" in tg.alerts()[-1]
        assert f"Abebe is delivering order {code}" in tg.last(OWNER)
        assert (await order(oid)).courier_id is not None

        # ---- Abebe hands it back: it goes to Sara only; she accepts, picks up and delivers
        await tg.press(ABEBE, "can't deliver it", name="Abebe")
        assert f"You handed order {code} back" in tg.last(ABEBE)
        assert "Abebe can't deliver" in tg.last(OWNER) and "1 other courier" in tg.last(OWNER)
        assert "Delivery offer" in tg.last(SARA)
        await tg.press(SARA, "Accept", name="Sara")
        await tg.press(SARA, "I picked it up", name="Sara")
        assert (await order(oid)).status == "shipped"
        assert any(code in x and "Shipped" in x for x in tg.texts(BUYER))
        await tg.press(SARA, "Delivered", name="Sara")
        o = await order(oid)
        assert (o.status, o.payment_status) == ("handed_over", "unpaid")  # waits for the buyer
        assert f"Order {code} is marked delivered" in tg.last(SARA)
        assert f"The courier delivered order <b>{code}</b>" in tg.last(OWNER)
        assert "Did you receive it?" in tg.last(BUYER)
        await tg.press(BUYER, "I received it")
        o = await order(oid)
        assert (o.status, o.payment_status, o.confirmed_by) == ("delivered", "paid", "buyer")
        assert tg.find_button(BUYER, "5⭐") and any(code in x and "Delivered" in x for x in tg.texts(OWNER))
        await tg.press(SARA, "Delivered", name="Sara")  # an old button on a closed order
        assert "closed" in tg.alerts()[-1]

        # ---- nobody accepts in 5 minutes: the shop is told once, with "offer again"
        oid2, code2 = await place_order()
        await tg.click(OWNER, f"ostat:{oid2}:accepted")
        await tg.click(OWNER, f"ostat:{oid2}:packed")
        await courier_no_taker(tg.bot)
        assert f"No courier took order {code2}" not in tg.last(OWNER)  # not yet
        async with session_factory() as s:
            o = await s.get(Order, oid2)
            o.courier_offered_at -= timedelta(minutes=6)
            await s.commit()
        await courier_no_taker(tg.bot)
        assert f"No courier took order {code2} in 5 minutes" in tg.last(OWNER)
        assert tg.find_button(OWNER, "Offer it again") == f"cfind:{oid2}"
        await courier_no_taker(tg.bot)
        assert sum(f"No courier took order {code2}" in x for x in tg.texts(OWNER)) == 1
        await tg.press(OWNER, "Offer it again")
        assert f"offered to 2 courier(s)" in tg.alerts()[-1]

        # ---- a courier who paused gets no offers; "Find a courier" on an accepted order; cancelling withdraws
        await tg.say(ABEBE, "/courier", name="Abebe")
        await tg.press(ABEBE, "Pause: Courier Shop", name="Abebe")
        assert "paused" in tg.last(ABEBE)
        oid3, code3 = await place_order()
        await tg.click(OWNER, f"ostat:{oid3}:accepted")
        await tg.click(OWNER, f"cfind:{oid3}")
        assert f"offered to 1 courier(s)" in tg.alerts()[-1]
        assert code3 in tg.last(SARA) and code3 not in tg.last(ABEBE)
        await tg.click(OWNER, f"ostat:{oid3}:cancelled")
        assert f"Order {code3} was cancelled" in tg.last(SARA)
        async with session_factory() as s:
            assert await s.scalar(select(CourierOffer).where(CourierOffer.order_id == oid3)) is None

        # ---- the dashboard's "packed" offers too
        oid4, code4 = await place_order()
        assert (await call("POST", f"/api/seller/orders/{oid4}/status", OWNER, {"status": "accepted"}))[0] == 200
        assert (await call("POST", f"/api/seller/orders/{oid4}/status", OWNER, {"status": "packed"}))[0] == 200
        assert code4 in tg.last(SARA) and "Delivery offer" in tg.last(SARA)

        # ---- the dashboard: courier list, who delivered, asking again, invite links; staff-only rules hold
        st, d = await call("GET", "/api/seller/settings", OWNER)
        assert [(c["name"], c["available"]) for c in d["couriers"]] == [("Abebe", False), ("Sara", True)]
        assert d["courier_max"] == 10
        st, d = await call("GET", "/api/seller/orders?filter=all", OWNER)
        by_id = {o["id"]: o for o in d["orders"]}
        assert by_id[oid]["courier"] == "Sara" and by_id[oid]["can_find_courier"] is False
        assert by_id[oid4]["courier_waiting"] is True and by_id[oid4]["can_find_courier"] is True
        st, d = await call("POST", f"/api/seller/orders/{oid4}/find-courier", OWNER)
        assert st == 200 and d["offered"] == 1 and d["order"]["courier_waiting"] is True  # Abebe is paused
        st, d = await call("POST", f"/api/seller/orders/{oid}/find-courier", OWNER)
        assert (st, d["error"]) == (409, "courier_not_now")
        st, d = await call("POST", "/api/seller/couriers/invite", OWNER)
        assert st == 200 and d["link"].startswith("https://t.me/testbot?start=courier_") and d["hours"] == 48
        assert (await call("POST", "/api/seller/couriers/invite", BUYER))[0] == 403  # not a seller

        # ---- removed couriers can't accept; leaving tells the owner; only the owner manages the list
        async with session_factory() as s:
            sara = await s.scalar(select(User).where(User.telegram_id == SARA))
            sara_id = sara.id
        await tg.click(STRANGER, f"courrm:{sara_id}")
        await tg.click(OWNER, f"courrm:{sara_id}")
        assert "removed you" in tg.last(SARA)
        await tg.press(SARA, "Accept", name="Sara")
        assert "no longer available" in tg.alerts()[-1]
        assert (await order(oid4)).courier_id is None
        st, d = await call("DELETE", f"/api/seller/couriers/{sara_id}", OWNER)
        assert (st, d["error"]) == (404, "courier_not_found")  # already removed in the chat
        st, d = await call("POST", f"/api/seller/orders/{oid4}/find-courier", OWNER)
        assert (st, d["error"]) == (409, "courier_none_free")  # only Abebe left, and he is paused
        await tg.say(ABEBE, "/courier", name="Abebe")
        await tg.press(ABEBE, "Leave: Courier Shop", name="Abebe")
        assert "Abebe left your couriers" in tg.last(OWNER)
        await tg.say(ABEBE, "/courier", name="Abebe")
        assert "aren't a courier for any shop" in tg.last(ABEBE)
        st, d = await call("POST", f"/api/seller/orders/{oid4}/find-courier", OWNER)
        assert (st, d["error"]) == (409, "courier_no_list")

        # ---- the list is capped at 10
        async with session_factory() as s:
            for i in range(10):
                u = User(telegram_id=97000 + i, name=f"C{i}", language="en")
                s.add(u)
                await s.flush()
                s.add(ShopCourier(shop_id=shop_id, user_id=u.id))
            await s.commit()
        await tg.press(OWNER, "Invite a courier")
        assert "You already have 10 couriers" in tg.alerts()[-1]
        async with session_factory() as s:
            with pytest.raises(members.CourierListFull):
                await members.create_invite(s, await s.get(Shop, shop_id), "courier")

        # ---- two couriers accepting at the same moment: exactly one gets the order (row lock)
        from app.services import dispatch

        async def try_accept(tid):
            async with session_factory() as s:
                u = await s.scalar(select(User).where(User.telegram_id == tid))
                try:
                    await dispatch.accept(s, oid4, u)
                    await asyncio.sleep(0.2)  # hold the lock while the other tries
                    await s.commit()
                    return "won"
                except dispatch.NotAccepted as e:
                    return e.reason

        assert sorted(await asyncio.gather(try_accept(97000), try_accept(97001))) == ["taken", "won"]
    finally:
        await client.close()
        await engine.dispose()
