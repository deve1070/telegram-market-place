"""Seeds a scratch database for the Mini App browser test:  python tests/e2e/seed.py"""

import asyncio
from decimal import Decimal

from sqlalchemy import select


async def main():
    from app.bot.main import prepare_database
    from tests.factories import reset_database
    from app.core.db import Base, engine, init_db, session_factory
    from app.models import DeliveryZone, DiscountCode, Product, ProductPhoto, Shop, ShopChannel, ShopMember, ShopPaymentAccount, User
    from app.services import variants
    from tests.factories import make_product, on_plan

    await reset_database()
    await prepare_database()
    async with session_factory() as s:
        owner = User(telegram_id=2001, name="Seller Sam", language="en")
        s.add(owner)
        await s.flush()
        shop = Shop(
            owner_id=owner.id,
            slug="stall",
            name='Awesome <img src=x onerror="window.__xss=1"> Stall',
            phone="+251911223344",
            city="Addis Ababa",
            status="active",
            verified=True,
            description="Shoes & radios <b>bold</b>",
            logo_file_id="LOGO1",
            cover_file_id="COVER1",
            address="Bole road",
            hours="Mon–Sat 9:00–19:00",
            policy="Delivery in Addis within 24 h. Returns within 3 days.",
            links={"telegram": "awesome_stall"},
        )
        quiet = Shop(
            owner_id=owner.id,
            slug="quiet",
            name="Quiet Corner",
            phone="+251911223344",
            city="Hawassa",
            status="active",
        )
        s.add_all([on_plan(shop), quiet])  # Pro: discount codes, export and a helper are tested below
        await s.flush()
        # a product with an option: the Light roast is in stock, the Dark one is sold out
        coffee = Product(shop_id=quiet.id, title="Coffee beans", brand="Yirga", attributes={"Origin": "Sidamo"},
                         options=[], variants=[], photos=[])
        variants.set_variants(coffee, [{"name": "Roast", "values": ["Light", "Dark"]}], [
            {"values": {"Roast": "Light"}, "price": Decimal("350"), "stock": 9, "sku": "", "active": True},
            {"values": {"Roast": "Dark"}, "price": Decimal("400"), "stock": 0, "sku": "", "active": True},
        ])
        s.add_all(
            [
                make_product(
                    shop_id=shop.id,
                    category_id=1,
                    title="Leather shoes",
                    description="Handmade",
                    price=Decimal("1500"),
                    stock=5,
                    photos=[
                        ProductPhoto(file_id="FILE1"),
                        ProductPhoto(file_id="FILE1b", position=1),
                    ],
                ),
                make_product(
                    shop_id=shop.id,
                    category_id=2,
                    title="Old radio",
                    description="Restored 1970s valve radio. " * 15,  # long: starts folded in the list
                    price=Decimal("200"),
                    stock=1,
                ),
                make_product(
                    shop_id=shop.id,
                    category_id=2,
                    title="Sold out lamp",
                    price=Decimal("90"),
                    stock=0,
                ),
                coffee,
                DeliveryZone(shop_id=shop.id, name="Bole", fee=Decimal("50")),
                DeliveryZone(shop_id=shop.id, name="Pickup at shop", fee=Decimal("0")),
                ShopPaymentAccount(
                    shop_id=shop.id,
                    provider="telebirr",
                    account_number="251911223344",
                    holder_name="Abebe Kebede",
                ),
            ]
        )
        helper = User(telegram_id=2002, name="Helper Hana", language="en")
        s.add(helper)
        await s.flush()
        s.add(ShopMember(shop_id=shop.id, user_id=helper.id, role="staff"))
        s.add(DiscountCode(shop_id=shop.id, code="SAVE10", kind="percent", value=Decimal("10")))
        s.add(ShopChannel(shop_id=shop.id, chat_id=-1009988776655, title="Stall Channel", username="stallchannel"))
        await s.commit()
    await engine.dispose()
    print("seeded")


asyncio.run(main())
