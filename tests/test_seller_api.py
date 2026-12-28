"""Seller dashboard API: access control, order handling, payment confirmation, products + photo upload, settings."""

import asyncio
import os
from decimal import Decimal

import pytest
from aiohttp import FormData
from aiohttp.test_utils import TestClient, TestServer

from tests.test_webapp import make_init_data

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
JPEG = b"\xff\xd8\xff\xe0" + b"0" * 200
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 200


def test_seller_api():
    asyncio.run(_run())


async def _run():
    from sqlalchemy import select
    from app.bot import server
    from app.bot.main import prepare_database
    from tests.factories import reset_database
    from app.core.db import Base, engine, init_db, session_factory
    from app.models import (
        DeliveryZone,
        Order,
        Payment,
        Product,
        ProductPhoto,
        Shop,
        ShopPaymentAccount,
        User,
    )
    from app.payments import registry
    from app.payments.base import FetchError
    from app.services import cart, orders
    from app.services import payments as pay_svc
    from app.webapp import api as webapp_api
    from app.webapp import seller_api
    from tests.factories import make_product
    from tests.harness import Tg

    async def lookup_down(ref, suffix):
        raise FetchError("fetch_failed")

    registry.FETCHERS["telebirr"] = lookup_down

    await engine.dispose()
    await reset_database()
    await prepare_database()
    webapp_api._photo_cache.clear()
    seller_api._upload_log.clear()

    A, B, BUYER, SUSP = (
        2001,
        2002,
        3001,
        2003,
    )  # seller A, seller B, a buyer, a suspended seller
    async with session_factory() as s:
        ua, ub, ubuyer, usus = (
            User(telegram_id=i, name=n, language="en")
            for i, n in (
                (A, "Abel Sam"),
                (B, "Berhane"),
                (BUYER, "Hanna G"),
                (SUSP, "Sus"),
            )
        )
        s.add_all([ua, ub, ubuyer, usus])
        await s.flush()
        shop_a = Shop(
            owner_id=ua.id,
            slug="alpha",
            name="Alpha",
            phone="+251911000001",
            city="Addis",
            status="active",
            verified=True,
        )
        shop_b = Shop(
            owner_id=ub.id,
            slug="beta",
            name="Beta",
            phone="+251911000002",
            city="Hawassa",
            status="active",
        )
        shop_s = Shop(
            owner_id=usus.id,
            slug="gamma",
            name="Gamma",
            phone="+251911000003",
            city="Adama",
            status="suspended",
        )
        s.add_all([shop_a, shop_b, shop_s])
        await s.flush()
        acct_a = ShopPaymentAccount(
            shop_id=shop_a.id,
            provider="telebirr",
            account_number="251911000001",
            holder_name="Abel Sam",
        )
        s.add_all(
            [
                acct_a,
                make_product(
                    shop_id=shop_a.id,
                    category_id=1,
                    title="Shoes",
                    price=1500,
                    stock=5,
                    photos=[ProductPhoto(file_id="F1")],
                ),
                make_product(
                    shop_id=shop_a.id, category_id=2, title="Radio", price=200, stock=9
                ),
                make_product(shop_id=shop_b.id, title="Beta thing", price=5, stock=3),
                DeliveryZone(shop_id=shop_b.id, name="Beta zone", fee=10),
                ShopPaymentAccount(
                    shop_id=shop_b.id,
                    provider="cbe",
                    account_number="1000123456789",
                    holder_name="Berhane",
                ),
            ]
        )
        await s.flush()
        pshoes = await s.scalar(select(Product).where(Product.title == "Shoes"))
        pbeta = await s.scalar(select(Product).where(Product.title == "Beta thing"))

        zone_b = await s.scalar(
            select(DeliveryZone).where(DeliveryZone.name == "Beta zone")
        )

        async def order(shop, product, account=None, zone=None):
            await cart.add(s, ubuyer.id, product.variants[0])
            o = await orders.place_order(
                s,
                ubuyer,
                "+251922334455",
                "Bole, near Edna Mall",
                9.01,
                38.76,
                account,
                zone,
            )
            await s.flush()
            return o

        o_cod = await order(shop_a, pshoes)  # COD, placed
        o_online = await order(
            shop_a, pshoes, acct_a
        )  # online: will be waiting for the seller's confirmation
        o_beta = await order(shop_b, pbeta, zone=zone_b)  # belongs to the OTHER seller
        r = await pay_svc.submit_proof(s, o_online, "CE1234567AB", "SHOT-1")
        assert r.kind == "needs_seller"
        pay_id = r.payment.id
        await s.commit()
        ids = {
            "cod": o_cod.id,
            "online": o_online.id,
            "beta": o_beta.id,
            "pshoes": pshoes.id,
            "pbeta": pbeta.id,
            "pbeta_variant": pbeta.variants[0].id,
            "acct_a": acct_a.id,
            "zone_b": (
                await s.scalar(
                    select(DeliveryZone).where(DeliveryZone.name == "Beta zone")
                )
            ).id,
            "acct_b": (
                await s.scalar(
                    select(ShopPaymentAccount).where(
                        ShopPaymentAccount.provider == "cbe"
                    )
                )
            ).id,
        }

    tg = Tg()
    app = server.create_app(tg.bot, tg.dp, secret="s" * 20, path="/webhook/" + "s" * 20)
    client = TestClient(TestServer(app))
    await client.start_server()

    async def call(method, path, uid=A, body=None, data=None, init=None):
        headers = {
            "X-Telegram-Init-Data": init if init is not None else make_init_data(uid)
        }
        r = await client.request(method, path, json=body, data=data, headers=headers)
        return r.status, (
            await r.json() if r.content_type == "application/json" else await r.read()
        )

    try:
        # ---------------- access control
        everywhere = [
            ("GET", "/api/seller/overview"),
            ("GET", "/api/seller/orders"),
            ("GET", "/api/seller/products"),
            ("GET", "/api/seller/settings"),
            ("POST", "/api/seller/products"),
            ("PATCH", "/api/seller/shop"),
            ("POST", f"/api/seller/orders/{ids['cod']}/status"),
        ]
        for m, path in everywhere:
            assert (await call(m, path, init=""))[0] == 401, path  # not signed in
            assert (await call(m, path, BUYER, body={}))[0] == 403, (
                path
            )  # a plain buyer
            assert (await call(m, path, SUSP, body={}))[0] == 403, (
                path
            )  # owner of a suspended shop
        assert (await client.get("/app/seller.js")).status == 200

        # ---------------- overview
        st, d = await call("GET", "/api/seller/overview")
        assert (
            st == 200 and d["shop"]["name"] == "Alpha" and d["shop"]["verified"] is True
        )
        assert d["todo"] == {
            "problems": 0,
            "new": 1,
            "pack": 0,
            "shipped": 0,
            "payments": 1,
            "disputes": 0,
        }
        assert (
            d["stats"]["today"] == 1
            and d["stats"]["sales_30d"] == 0
            and d["plan"]["name"] == "Free"
        )
        assert (d["plan"]["products_used"], d["plan"]["products_limit"]) == (2, 10)
        assert (await call("GET", "/api/seller/overview", B))[1]["todo"][
            "new"
        ] == 1  # B only counts B's own order

        # ---------------- orders: filters, details, isolation
        st, d = await call("GET", "/api/seller/orders")
        assert [o["id"] for o in d["orders"]] == [ids["cod"]]
        o = d["orders"][0]
        assert (
            o["phone"],
            o["address"],
            o["lat"],
            o["buyer"],
            o["next_status"],
            o["can_cancel"],
        ) == ("+251922334455", "Bole, near Edna Mall", 9.01, "Hanna", "accepted", True)
        assert o["items"] == [{"title": "Shoes", "variant": "", "qty": 1, "price": 1500.0}]
        assert [
            x["id"]
            for x in (await call("GET", "/api/seller/orders?filter=payment"))[1][
                "orders"
            ]
        ] == [ids["online"]]
        assert {
            x["id"]
            for x in (await call("GET", "/api/seller/orders?filter=all"))[1]["orders"]
        } == {ids["cod"], ids["online"]}
        assert (await call("GET", "/api/seller/orders?filter=nope"))[0] == 400
        assert (await call("GET", "/api/seller/orders", B))[1]["orders"][0][
            "id"
        ] == ids["beta"]
        for path, body in (
            (f"/api/seller/orders/{ids['beta']}/status", {"status": "accepted"}),
        ):
            assert (await call("POST", path, A, body))[
                0
            ] == 404  # another seller's order
        assert (
            await call(
                "POST", "/api/seller/orders/abc/status", A, {"status": "accepted"}
            )
        )[0] == 404

        # ---------------- order progression + buyer notifications
        sp = lambda oid, status, uid=A: call(
            "POST", f"/api/seller/orders/{oid}/status", uid, {"status": status}
        )
        assert (await sp(ids["cod"], "shipped"))[0] == 409  # can't skip steps
        assert (await sp(ids["cod"], "delivered"))[
            0
        ] == 409  # only the buyer confirms delivery
        assert (await sp(ids["online"], "accepted"))[
            0
        ] == 409  # payment not confirmed yet
        n = len(tg.texts(BUYER))
        for status in ("accepted", "packed", "shipped"):
            st, d = await sp(ids["cod"], status)
            assert st == 200 and d["order"]["status"] == status
        assert len(tg.texts(BUYER)) == n + 3 and "Shipped" in tg.last(
            BUYER
        )  # the buyer hears about every step
        assert d["order"]["next_status"] == "handed_over" and d["order"]["can_cancel"] is False
        assert (await sp(ids["cod"], "cancelled"))[0] == 409  # too late to cancel
        # the seller reports the delivery: the buyer is asked, and only the buyer (or time) makes it delivered
        st, d = await sp(ids["cod"], "handed_over")
        assert st == 200 and d["order"]["status"] == "handed_over" and d["order"]["next_status"] is None
        assert "Did you receive it?" in tg.last(BUYER)
        assert (await sp(ids["cod"], "delivered"))[0] == 409

        # ---------------- payment confirmation
        st, d = await call("GET", "/api/seller/orders?filter=payment")
        pend = d["orders"][0]["pending_payment"]
        assert (
            pend["id"] == pay_id
            and pend["reference"] == "CE1234567AB"
            and pend["provider"] == "Telebirr"
            and pend["has_screenshot"]
        )
        st, shot = await call("GET", f"/api/seller/payments/{pay_id}/screenshot")
        assert st == 200 and shot.startswith(b"\xff\xd8")
        assert (await call("GET", f"/api/seller/payments/{pay_id}/screenshot", B))[
            0
        ] == 404  # not B's payment
        assert (
            await call(
                "POST", f"/api/seller/payments/{pay_id}/decide", B, {"received": True}
            )
        )[0] == 404
        assert (
            await call(
                "POST", f"/api/seller/payments/{pay_id}/decide", A, {"received": "yes"}
            )
        )[0] == 400
        n_owner = len(tg.texts(A))
        st, d = await call(
            "POST", f"/api/seller/payments/{pay_id}/decide", A, {"received": True}
        )
        assert (
            st == 200
            and (d["order"]["status"], d["order"]["payment_status"])
            == ("placed", "paid")
            and d["order"]["pending_payment"] is None
        )
        assert (
            any("confirmed your payment" in t_ for t_ in tg.texts(BUYER))
            and len(tg.texts(A)) == n_owner + 1
        )  # buyer told; seller gets the paid order
        assert (
            await call(
                "POST", f"/api/seller/payments/{pay_id}/decide", A, {"received": True}
            )
        )[0] == 409  # decided once
        st, d = await sp(ids["online"], "accepted")
        assert st == 200
        # denial path on a fresh order
        async with session_factory() as s:
            u = await s.scalar(select(User).where(User.telegram_id == BUYER))
            acct = await s.get(ShopPaymentAccount, ids["acct_a"])
            prod = await s.get(Product, ids["pshoes"])
            await cart.add(s, u.id, prod.variants[0])
            o2 = await orders.place_order(
                s, u, "+251922334455", "Piassa", None, None, acct
            )
            r2 = await pay_svc.submit_proof(s, o2, "CE7654321ZZ")
            await s.commit()
            pay2 = r2.payment.id
        st, d = await call(
            "POST", f"/api/seller/payments/{pay2}/decide", A, {"received": False}
        )
        assert (
            st == 200
            and d["order"]["payment_status"] == "awaiting"
            and any("hasn't arrived" in t_ for t_ in tg.texts(BUYER))
        )
        assert (await call("GET", f"/api/seller/payments/{pay2}/screenshot"))[
            0
        ] == 404  # no screenshot was sent for this one

        # ---------------- products
        st, d = await call("GET", "/api/seller/products")
        assert [p["title"] for p in d["items"]] == ["Radio", "Shoes"] and d[
            "quota"
        ] == {"used": 2, "limit": 10, "unlimited": False}

        async def bad(body, code, status=400):
            st_, d_ = await call("POST", "/api/seller/products", A, body)
            assert (st_, d_["error"]) == (status, code), (body, st_, d_)

        def one(price, stock):  # the variant table of a product without options
            return {"options": [], "variants": [{"values": {}, "price": price, "stock": stock}]}

        good = {
            "title": "Lamp",
            "description": "Brass",
            "category_id": 1,
            **one("90.5", 4),
        }
        await bad({**good, "title": "  "}, "title")
        for price in (0, -5, "abc", "NaN", 10**9):
            await bad({**good, **one(price, 4)}, "price")
        for stock in (-1, "lots"):
            await bad({**good, **one("90.5", stock)}, "stock")
        await bad({**good, "category_id": 9999}, "category")
        await bad({k: v for k, v in good.items() if k != "variants"}, "variants")  # price/stock are required
        await bad({**good, "condition": "broken"}, "condition")
        await bad({**good, "attributes": ["RAM"]}, "attributes")
        st, d = await call("POST", "/api/seller/products", A, good)
        lamp = d["product"]
        assert (
            st == 200
            and lamp["price"] == 90.5
            and lamp["stock"] == 4
            and lamp["status"] == "active"
            and lamp["category_id"] == 1
            and (lamp["brand"], lamp["condition"], lamp["options"]) == ("", "new", [])
            and [(v["label"], v["price"], v["stock"]) for v in lamp["variants"]] == [("", 90.5, 4)]
        )
        # edit: the single variant keeps its id when its price and stock change
        st, d = await call(
            "PATCH",
            f"/api/seller/products/{lamp['id']}",
            A,
            {**one(120, 0), "title": "Brass lamp", "status": "hidden", "brand": " Philips ",
             "attributes": {"Power": " 40 W ", "Empty": "  "}},
        )
        assert (
            d["product"]["price"] == 120.0
            and d["product"]["stock"] == 0
            and d["product"]["status"] == "hidden"
            and d["product"]["brand"] == "Philips"
            and d["product"]["attributes"] == {"Power": "40 W"}  # trimmed; empty details dropped
            and d["product"]["variants"][0]["id"] == lamp["variants"][0]["id"]
        )
        assert (
            await call(
                "PATCH", f"/api/seller/products/{lamp['id']}", A, {"status": "gone"}
            )
        )[0] == 400
        assert (
            await call("PATCH", f"/api/seller/products/{lamp['id']}", B, one(1, 1))
        )[0] == 404  # not B's product
        assert (
            await call("PATCH", f"/api/seller/products/{ids['pbeta']}", A, one(1, 1))
        )[0] == 404

        # ---------------- options and variants
        size_color = [
            {"name": "Size", "values": ["S", "M"]},
            {"name": "Color", "values": ["Red"]},
        ]

        def row(size, price, stock, active=True, color="Red"):
            return {"values": {"Size": size, "Color": color}, "price": price, "stock": stock,
                    "sku": f"TS-{size}", "active": active}

        shirt = {"title": "T-shirt", "condition": "used", "options": size_color,
                 "variants": [row("S", 100, 2), row("M", 120, 0)]}
        for broken, code in (
            ({"options": size_color + [{"name": "Fit", "values": ["Slim"]}]}, "options"),  # at most 2 options
            ({"options": [{"name": "Size", "values": ["S", "s"]}]}, "options"),  # same value twice
            ({"options": [{"name": "Size", "values": []}]}, "options"),
            ({"variants": [{"values": {"Size": "S"}, "price": 1, "stock": 1}]}, "variant_values"),  # no Color
            ({"variants": [row("XL", 1, 1)]}, "variant_values"),  # not one of the sizes
            ({"variants": [row("S", 1, 1), row("S", 2, 2)]}, "variant_duplicate"),
            ({"variants": [row("S", 1, 1, active=False)]}, "variant_none_active"),
            ({"variants": []}, "variants"),
        ):
            await bad({**shirt, **broken}, code)
        st, d = await call("POST", "/api/seller/products", A, shirt)
        assert st == 200, d
        sh = d["product"]
        assert (sh["price"], sh["price_varies"], sh["stock"], sh["condition"]) == (100.0, True, 2, "used")
        assert [(v["label"], v["sku"], v["price"], v["stock"]) for v in sh["variants"]] == [
            ("S / Red", "TS-S", 100.0, 2),
            ("M / Red", "TS-M", 120.0, 0),
        ]
        s_id, m_id = (v["id"] for v in sh["variants"])
        # a variant left out of the table is switched off (kept, so orders can still give stock back) ...
        st, d = await call("PATCH", f"/api/seller/products/{sh['id']}", A,
                           {"options": size_color, "variants": [row("S", 100, 2)]})
        assert [(v["id"], v["active"]) for v in d["product"]["variants"]] == [(s_id, True), (m_id, False)]
        buyer_view = (await call("GET", f"/api/products/{sh['id']}", BUYER))[1]["product"]
        assert [v["id"] for v in buyer_view["variants"]] == [s_id]  # buyers only see switched-on variants
        assert (buyer_view["price"], buyer_view["price_varies"]) == (100.0, False)
        # ... and adding the same combination again switches the same row back on
        st, d = await call("PATCH", f"/api/seller/products/{sh['id']}", A,
                           {"options": size_color, "variants": [row("M", 130, 5), row("S", 100, 2)]})
        assert [(v["id"], v["active"], v["price"]) for v in d["product"]["variants"]] == [
            (m_id, True, 130.0),
            (s_id, True, 100.0),
        ]  # in the seller's new order
        # a buyer orders one variant: only that variant's stock goes down, and the order line says which one
        st, d = await call("POST", "/api/checkout", BUYER, {
            "shop_id": sh["shop_id"], "items": [{"variant_id": m_id, "qty": 2}], "phone": "0922334455",
            "address": "Bole", "method": "cod"})
        assert st == 200, d
        async with session_factory() as s:
            shirt_row = await s.get(Product, sh["id"])
            assert {v.id: v.stock for v in shirt_row.variants} == {m_id: 3, s_id: 2}
        orders_view = (await call("GET", "/api/orders", BUYER))[1]["orders"]
        assert orders_view[0]["items"] == [{"title": "T-shirt", "variant": "M / Red", "qty": 2, "price": 130.0}]
        assert (await call("POST", "/api/checkout", BUYER, {
            "shop_id": sh["shop_id"], "items": [{"variant_id": ids["pbeta_variant"], "qty": 1}],
            "phone": "0922334455", "address": "Bole", "method": "cod"}))[1]["error"] == "items"  # other shop's variant

        my_shop_id = (await call("GET", "/api/seller/overview"))[1]["shop"]["id"]
        assert "Brass lamp" not in str(
            (await call("GET", f"/api/shops/{my_shop_id}/products", BUYER))[1]
        )  # hidden from buyers
        assert [
            p["title"]
            for p in (await call("GET", "/api/seller/products?q=lamp"))[1]["items"]
        ] == ["Brass lamp"]  # sellers still see it
        # plan limit: Free = 10 products (Radio, Shoes, Brass lamp, T-shirt so far)
        for i in range(6):
            assert (
                await call(
                    "POST", "/api/seller/products", A, {**good, "title": f"Filler {i}"}
                )
            )[0] == 200
        st, d = await call("POST", "/api/seller/products", A, good)
        assert (st, d["error"], d["limit"]) == (402, "plan_limit", 10)

        # ---------------- photo upload
        def upload(data, name="file"):
            f = FormData()
            f.add_field(name, data, filename="p.jpg", content_type="image/jpeg")
            return f

        photos_url = f"/api/seller/products/{ids['pshoes']}/photos"

        async def stored_file_ids():
            async with session_factory() as s:
                return [
                    ph.file_id
                    for ph in (await s.get(Product, ids["pshoes"])).photos
                ]

        n_del = len(tg.sent("DeleteMessage"))
        st, d = await call("POST", photos_url, A, data=upload(JPEG))
        assert st == 200 and len(d["product"]["photos"]) == 2  # added after the existing one
        files = await stored_file_ids()
        assert files[0] == "F1" and files[1].startswith(
            "uploaded-"
        )  # new Telegram file_id stored, the old cover stays first
        assert (
            len(tg.sent("DeleteMessage")) == n_del + 1
        )  # the helper message was removed from the chat
        assert (
            await call(
                "POST",
                photos_url,
                A,
                data=upload(PNG),
            )
        )[0] == 200
        assert (
            await call(
                "POST",
                photos_url,
                A,
                data=upload(b"GIF89a" + b"0" * 50),
            )
        )[0] == 415  # not jpeg/png
        assert (
            await call(
                "POST",
                photos_url,
                A,
                data=upload(b"<html>" + b"0" * 50),
            )
        )[0] == 415
        assert (
            await call(
                "POST",
                photos_url,
                A,
                data=upload(JPEG + b"0" * 5_100_000),
            )
        )[0] == 413
        assert (
            await call(
                "POST",
                photos_url,
                A,
                data=upload(JPEG, name="other"),
            )
        )[0] == 400
        assert (
            await call(
                "POST",
                photos_url,
                B,
                data=upload(JPEG),
            )
        )[0] == 404
        photo_ids = (await call("GET", f"/api/products/{ids['pshoes']}", BUYER))[1][
            "product"
        ]["photos"]
        assert len(photo_ids) == 3  # F1, the JPEG and the PNG

        # reorder: the last photo becomes the cover; the order must name every photo exactly once
        new_order = [photo_ids[2], photo_ids[0], photo_ids[1]]
        st, d = await call("POST", photos_url + "/order", A, {"ids": new_order})
        assert st == 200 and d["product"]["photos"] == new_order
        assert (await call("GET", f"/api/products/{ids['pshoes']}", BUYER))[1][
            "product"
        ]["photos"] == new_order  # buyers see the new cover first
        for bad in ([photo_ids[0]], new_order + [photo_ids[0]], [10**8, 10**8 + 1, 10**8 + 2], "x"):
            assert (await call("POST", photos_url + "/order", A, {"ids": bad}))[0] == 400
        assert (
            await call(
                "POST",
                f"/api/seller/products/{ids['pshoes']}/photos/order",
                B,
                {"ids": new_order},
            )
        )[0] == 404  # another seller's product

        # remove a photo: gone from the product and no longer served (even from the cache)
        assert (await client.get(f"/api/photos/{photo_ids[0]}")).status == 200
        st, d = await call("DELETE", f"{photos_url}/{photo_ids[0]}", A)
        assert st == 200 and d["product"]["photos"] == [photo_ids[2], photo_ids[1]]
        assert (await client.get(f"/api/photos/{photo_ids[0]}")).status == 404
        assert (await call("DELETE", f"{photos_url}/{photo_ids[0]}", A))[0] == 404
        assert (await call("DELETE", f"{photos_url}/{photo_ids[1]}", B))[0] == 404
        assert len(await stored_file_ids()) == 2

        # at most 8 photos per product
        for _ in range(6):
            assert (await call("POST", photos_url, A, data=upload(JPEG)))[0] == 200
        st, d = await call("POST", photos_url, A, data=upload(JPEG))
        assert (st, d["error"]) == (409, "too_many_photos")
        assert len(await stored_file_ids()) == 8

        # ---------------- settings
        st, d = await call("GET", "/api/seller/settings")
        assert (
            d["shop"]["slug"] == "alpha"
            and d["share_link"] == "https://t.me/testbot?start=shop_alpha"
        )
        assert [a["provider"] for a in d["accounts"]] == ["telebirr"] and {
            c["name"] for c in d["categories"]
        } >= {"Fashion & Clothing", "Electronics"}
        assert {p["key"] for p in d["providers"]} == {
            "telebirr",
            "mpesa",
            "cbebirr",
            "cbe",
            "boa",
            "dashen",
            "other",
        }
        st, d = await call(
            "PATCH",
            "/api/seller/shop",
            A,
            {
                "description": "Best shoes",
                "city": "Bole",
                "phone": "0944556677",
                "name": "Alpha Shoes",
            },
        )
        assert (
            d["shop"]["description"],
            d["shop"]["city"],
            d["shop"]["phone"],
            d["shop"]["name"],
        ) == ("Best shoes", "Bole", "+251944556677", "Alpha Shoes")
        assert (await call("PATCH", "/api/seller/shop", A, {"phone": "123"}))[1][
            "error"
        ] == "phone"
        assert (await call("PATCH", "/api/seller/shop", A, {"accept_cod": "no"}))[1][
            "error"
        ] == "accept_cod"

        # ---------------- shop profile: address, hours, policy, links, logo and cover
        st, d = await call("PATCH", "/api/seller/shop", A, {
            "address": " Bole road,  next to Edna Mall ", "hours": "Mon–Sat 9:00–19:00",
            "policy": "Delivery in Addis within 24 h. Returns within 3 days.",
            "links": {"telegram": "@alpha_shoes", "instagram": "https://www.instagram.com/alpha.shoes/", "tiktok": ""},
        })
        assert st == 200 and d["shop"]["address"] == "Bole road, next to Edna Mall"
        assert d["shop"]["links"] == {"telegram": "alpha_shoes", "instagram": "alpha.shoes", "tiktok": "", "facebook": ""}
        for bad_links in (
            {"telegram": "https://evil.example/alpha"},  # a link to another site
            {"telegram": "bad name!"},
            {"website": "alpha.com"},  # not one of the sites
            ["alpha"],
        ):
            assert (await call("PATCH", "/api/seller/shop", A, {"links": bad_links}))[1]["error"] == "links", bad_links
        st, d = await call("POST", "/api/seller/shop/logo", A, data=upload(PNG))
        assert st == 200 and d["shop"]["logo"].startswith(f"/api/shops/{my_shop_id}/logo?v=") and d["shop"]["cover"] is None
        assert (await call("POST", "/api/seller/shop/cover", A, data=upload(b"GIF89a" + b"0" * 50)))[0] == 415
        assert (await call("POST", "/api/seller/shop/banner", A, data=upload(JPEG)))[0] == 404  # only logo and cover
        logo_url = d["shop"]["logo"]
        r = await client.get(logo_url)
        assert r.status == 200 and (await r.read()).startswith(b"\xff\xd8")  # served to anyone, like product photos
        st, d = await call("GET", f"/api/shops/{my_shop_id}", BUYER)
        prof = d["profile"]
        assert d["shop"]["logo"] == logo_url and prof["cover"] is None and prof["hours"] == "Mon–Sat 9:00–19:00"
        assert prof["links"] == [
            {"kind": "telegram", "url": "https://t.me/alpha_shoes"},
            {"kind": "instagram", "url": "https://instagram.com/alpha.shoes"},
        ]  # always built from the username, never the seller's own text
        assert isinstance(prof["delivered"], int) and prof["joined"].endswith("Z")
        st, d = await call("DELETE", "/api/seller/shop/logo", A)
        assert st == 200 and d["shop"]["logo"] is None
        assert (await client.get(logo_url)).status == 404
        # a zone, then check the buyer API sees it
        assert (
            await call("POST", "/api/seller/zones", A, {"name": "Bole", "fee": -1})
        )[0] == 400
        assert (await call("POST", "/api/seller/zones", A, {"name": "", "fee": 10}))[
            0
        ] == 400
        st, d = await call("POST", "/api/seller/zones", A, {"name": "Bole", "fee": 50})
        zone_id = d["zones"][0]["id"]
        assert d["zones"] == [{"id": zone_id, "name": "Bole", "fee": 50.0}]
        assert (await call("DELETE", f"/api/seller/zones/{ids['zone_b']}", A))[
            0
        ] == 404  # B's zone
        # accounts: normalisation, validation, ownership
        assert (
            await call(
                "POST",
                "/api/seller/accounts",
                A,
                {"provider": "bitcoin", "number": "1", "holder": "x"},
            )
        )[1]["error"] == "provider"
        assert (
            await call(
                "POST",
                "/api/seller/accounts",
                A,
                {"provider": "telebirr", "number": "12", "holder": "x"},
            )
        )[1]["error"] == "number"
        assert (
            await call(
                "POST",
                "/api/seller/accounts",
                A,
                {"provider": "other", "number": "123456789", "holder": "x"},
            )
        )[1]["error"] == "label"
        st, d = await call(
            "POST",
            "/api/seller/accounts",
            A,
            {"provider": "mpesa", "number": "0711 22 33 44", "holder": "Abel Sam"},
        )
        assert d["accounts"][-1]["number"] == "251711223344"
        st, d = await call(
            "POST",
            "/api/seller/accounts",
            A,
            {
                "provider": "other",
                "label": "Awash",
                "number": "0132-0123-456",
                "holder": "Abel",
            },
        )
        assert d["accounts"][-1]["number"] == "01320123456" and d["accounts"][-1][
            "label"
        ].startswith("Awash")
        assert (await call("DELETE", f"/api/seller/accounts/{ids['acct_b']}", A))[
            0
        ] == 404  # B's account
        # COD can only be switched off while another way to pay exists
        st, d = await call("PATCH", "/api/seller/shop", A, {"accept_cod": False})
        assert st == 200 and d["shop"]["accept_cod"] is False
        st, shop_view = await call("GET", f"/api/shops/{my_shop_id}", BUYER)
        assert (
            shop_view["methods"]["cod"] is False
            and len(shop_view["methods"]["accounts"]) == 3
            and shop_view["zones"][0]["name"] == "Bole"
        )
        accts = (await call("GET", "/api/seller/settings"))[1]["accounts"]
        for a in accts[:-1]:
            assert (await call("DELETE", f"/api/seller/accounts/{a['id']}", A))[
                0
            ] == 200
        st, d = await call("DELETE", f"/api/seller/accounts/{accts[-1]['id']}", A)
        assert (st, d["error"]) == (
            409,
            "need_account",
        )  # last way to pay stays while COD is off
        assert (await call("PATCH", "/api/seller/shop", A, {"accept_cod": True}))[
            0
        ] == 200
        assert (await call("DELETE", f"/api/seller/accounts/{accts[-1]['id']}", A))[
            0
        ] == 200
        assert (await call("PATCH", "/api/seller/shop", A, {"accept_cod": False}))[1][
            "error"
        ] == "need_account"  # no account left
        assert (await call("DELETE", f"/api/seller/zones/{zone_id}", A))[1][
            "zones"
        ] == []
    finally:
        await client.close()
        await engine.dispose()
