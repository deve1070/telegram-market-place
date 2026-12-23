from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Category, Product, Shop

DEFAULT_CATEGORIES = [
    ("Fashion & Clothing", "ፋሽን እና ልብስ"), ("Electronics", "ኤሌክትሮኒክስ"),
    ("Phones & Accessories", "ስልክ እና መለዋወጫ"), ("Home & Furniture", "ቤት እና የቤት ዕቃ"),
    ("Beauty & Health", "ውበት እና ጤና"), ("Food & Groceries", "ምግብ እና ሸቀጣ ሸቀጥ"),
    ("Books & Stationery", "መጻሕፍት እና የጽህፈት መሳሪያ"), ("Kids & Toys", "ልጆች እና መጫወቻ"),
    ("Vehicles & Parts", "ተሽከርካሪ እና መለዋወጫ"), ("Other", "ሌላ"),
]


async def seed_categories(session: AsyncSession) -> None:
    if (await session.execute(select(Category.id).limit(1))).first():
        return
    session.add_all(Category(name_en=en, name_am=am) for en, am in DEFAULT_CATEGORIES)


async def list_categories(session: AsyncSession):
    return (await session.scalars(select(Category).order_by(Category.id))).all()


def cat_name(c: Category, lang: str | None) -> str:
    return c.name_am if lang == "am" else c.name_en


async def list_active_shops(session: AsyncSession):
    return (await session.scalars(select(Shop).where(Shop.status == "active").order_by(Shop.name))).all()


async def get_shop(session: AsyncSession, shop_id: int):
    return await session.get(Shop, shop_id)


async def get_shop_by_slug(session: AsyncSession, slug: str):
    return await session.scalar(select(Shop).where(Shop.slug == slug))


async def list_products(session: AsyncSession, shop_id: int, category_id: int | None = None,
                        include_hidden: bool = False, limit: int = 30, offset: int = 0):
    q = select(Product).where(Product.shop_id == shop_id)
    if not include_hidden:
        q = q.where(Product.status == "active")
    if category_id:
        q = q.where(Product.category_id == category_id)
    return (await session.scalars(q.order_by(Product.id.desc()).limit(limit).offset(offset))).all()


async def get_product(session: AsyncSession, product_id: int):
    return await session.get(Product, product_id)


def product_link(bot_username: str, product_id: int) -> str:
    """Opens the product card in the bot's chat (channel posts and inline sharing use it)."""
    return f"https://t.me/{bot_username}?start=p_{product_id}"


async def visible_product(session: AsyncSession, product_id: int) -> Product | None:
    """The product if buyers may see it: shown by its seller, in an active shop."""
    p = await session.get(Product, product_id)
    if not p or p.status != "active":
        return None
    shop = await session.get(Shop, p.shop_id)
    return p if shop and shop.status == "active" else None


# Suggested details per category (by English name) in each language. Sellers may fill them, leave them empty, or add
# their own; the names are stored as typed, so a product reads in the language its seller wrote it in.
_COMMON = {"en": ["Warranty", "Country of origin"], "am": ["ዋስትና", "የተመረተበት ሀገር"]}
ATTRIBUTE_TEMPLATES = {
    "Fashion & Clothing": {"en": ["Material", "Gender", "Fit"], "am": ["ጨርቅ", "ፆታ", "ልክ"]},
    "Electronics": {"en": ["Model", "Power", "Color"], "am": ["ሞዴል", "ኃይል", "ቀለም"]},
    "Phones & Accessories": {
        "en": ["Model", "Storage", "RAM", "Color", "Battery"],
        "am": ["ሞዴል", "ማከማቻ", "ራም", "ቀለም", "ባትሪ"],
    },
    "Home & Furniture": {"en": ["Material", "Dimensions", "Weight"], "am": ["ቁሳቁስ", "ልኬት", "ክብደት"]},
    "Beauty & Health": {"en": ["Volume", "Skin type", "Expiry date"], "am": ["መጠን", "የቆዳ አይነት", "የሚያበቃበት ቀን"]},
    "Food & Groceries": {"en": ["Weight", "Expiry date", "Ingredients"], "am": ["ክብደት", "የሚያበቃበት ቀን", "ግብዓቶች"]},
    "Books & Stationery": {"en": ["Author", "Language", "Pages"], "am": ["ደራሲ", "ቋንቋ", "ገጾች"]},
    "Kids & Toys": {"en": ["Age range", "Material"], "am": ["የዕድሜ ክልል", "ቁሳቁስ"]},
    "Vehicles & Parts": {"en": ["Make", "Model", "Year", "Part number"], "am": ["አምራች", "ሞዴል", "ዓመት", "የክፍል ቁጥር"]},
}


def attribute_template(c: Category | None, lang: str | None) -> list[str]:
    key = "am" if lang == "am" else "en"
    own = ATTRIBUTE_TEMPLATES.get(c.name_en, {}).get(key, []) if c else []
    return own + _COMMON[key]
