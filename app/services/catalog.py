from sqlalchemy import and_, case, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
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


# names of the default categories in the languages that have no column of their own (drafts: need review)
CATEGORY_NAMES = {
    "om": {
        "Fashion & Clothing": "Faashinii fi Uffata", "Electronics": "Elektirooniksii",
        "Phones & Accessories": "Bilbilaa fi Meeshaalee", "Home & Furniture": "Manaa fi Meeshaa Manaa",
        "Beauty & Health": "Bareedinaa fi Fayyaa", "Food & Groceries": "Nyaataa fi Meeshaalee Daldalaa",
        "Books & Stationery": "Kitaabotaa fi Meeshaa Barreessaa", "Kids & Toys": "Ijoollee fi Meeshaa Taphaa",
        "Vehicles & Parts": "Konkolaataa fi Kutaalee", "Other": "Kan Biraa",
    },
    "ti": {
        "Fashion & Clothing": "ፋሽንን ክዳንን", "Electronics": "ኤሌክትሮኒክስ", "Phones & Accessories": "ስልክን ተወሰኽትን",
        "Home & Furniture": "ገዛን ኣቑሑ ገዛን", "Beauty & Health": "ጽባቐን ጥዕናን", "Food & Groceries": "መግብን ሸቐጥን",
        "Books & Stationery": "መጻሕፍትን ናውቲ ጽሕፈትን", "Kids & Toys": "ቆልዑን መጻወቲን",
        "Vehicles & Parts": "ተሽከርከርትን መለዋወጢን", "Other": "ካልእ",
    },
}


def cat_name(c: Category, lang: str | None) -> str:
    if lang == "am":
        return c.name_am
    return CATEGORY_NAMES.get(lang or "", {}).get(c.name_en, c.name_en)


def listing_order(featured: set[int]) -> tuple:
    """How shops are listed everywhere (chat, Mini App, advert website): featured first (plans.featured_ids), then
    verified, then by name."""
    return case((Shop.id.in_(featured), 0), else_=1), Shop.verified.desc(), func.lower(Shop.name)


async def list_active_shops(session: AsyncSession, featured: set[int]):
    return (await session.scalars(select(Shop).where(Shop.status == "active").order_by(*listing_order(featured)))).all()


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


async def shop_products_page(session: AsyncSession, shop_id: int, category_id: int | None = None, text: str = "",
                             page: int = 0, size: int = 24) -> tuple[list[Product], bool]:
    """One page of a shop's visible products, newest first, optionally in one category or matching a title search.
    Returns the products and whether another page follows (the storefront and the advert website use it)."""
    q = select(Product).where(Product.shop_id == shop_id, Product.status == "active")
    if category_id:
        q = q.where(Product.category_id == category_id)
    text = text.strip()[:60]
    if text:
        q = q.where(Product.title.ilike("%" + text.replace("%", r"\%").replace("_", r"\_") + "%", escape="\\"))
    rows = (await session.scalars(q.order_by(Product.id.desc()).limit(size + 1).offset(page * size))).all()
    return list(rows[:size]), len(rows) > size


async def shop_categories(session: AsyncSession, shop_id: int) -> list[Category]:
    """The categories that hold at least one of the shop's visible products."""
    cat_ids = select(Product.category_id).where(Product.shop_id == shop_id, Product.status == "active")
    return list((await session.scalars(select(Category).where(Category.id.in_(cat_ids)).order_by(Category.id))).all())


# ---------- advert website ----------
def on_website():
    """SQL condition for the shops the advert website lists: active, switched on by the owner (Shop.on_website), and
    holding at least one visible product."""
    has_product = exists().where(Product.shop_id == Shop.id, Product.status == "active")
    return and_(Shop.status == "active", Shop.on_website.is_(True), has_product)


def website_enabled() -> bool:
    return bool(settings.site_url)


def website_shop_url(shop: Shop) -> str | None:
    """The shop's page on the advert website, while the owner has it switched on."""
    return f"{settings.site_url.rstrip('/')}/shops/{shop.slug}" if website_enabled() and shop.on_website else None


async def get_product(session: AsyncSession, product_id: int):
    return await session.get(Product, product_id)


def shop_link(bot_username: str, slug: str) -> str:
    """Opens the shop's storefront in the bot's chat (the seller's share link, QR posters, buttons in messages)."""
    return f"https://t.me/{bot_username}?start=shop_{slug}"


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
_COMMON = {"en": ["Warranty", "Country of origin"], "am": ["ዋስትና", "የተመረተበት ሀገር"],
           "om": ["Wabii", "Biyya itti oomishame"], "ti": ["ውሕስና", "ዝተሰርሓሉ ሃገር"]}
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
    """In the seller's language when the category has it there, otherwise in English."""
    key = lang if lang in _COMMON else "en"
    if c and key not in ATTRIBUTE_TEMPLATES.get(c.name_en, {}):
        key = "en"
    own = ATTRIBUTE_TEMPLATES.get(c.name_en, {}).get(key, []) if c else []
    return own + _COMMON[key if key in _COMMON else "en"]
