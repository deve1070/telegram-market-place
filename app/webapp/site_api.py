"""/api/site/*: what the advert website (site/ in this repository) may know about the marketplace.

Only the website's server calls these endpoints: every request must carry the shared key SITE_API_KEY in the
X-Site-Key header, and with no key configured the endpoints do not exist (404). They return public facts only, the
same ones the storefront shows to any Telegram user: no phone numbers, no buyers, no orders. A shop is listed only
while catalog.on_website() holds (active, switched on by its owner, at least one visible product).

Picture addresses are relative to the bot's public address: shop logos and covers as /api/shops/{id}/logo?v=…,
product photos as ids served by /api/photos/{id}."""

import hmac
import logging

from aiohttp import web
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import session_factory
from app.core.utils import esc
from app.i18n import LANGS
from app.models import Category, Order, Product, Shop
from app.services import catalog, deals, plans, search, social_proof
from app.webapp.api import product_json, shop_json, shop_profile_json
from app.webapp.keys import BOT_KEY

log = logging.getLogger(__name__)
PAGE = 24
SITEMAP_MAX = 40_000  # one sitemap file holds at most 50 000 addresses; the rest of the site needs room too


class SiteError(Exception):
    def __init__(self, status: int, code: str):
        super().__init__(code)
        self.status, self.code = status, code


def site_only(fn):
    """Check the shared key, give the handler a read-only database session."""

    async def wrapper(request: web.Request) -> web.Response:
        key = settings.site_api_key
        if not key:
            raise web.HTTPNotFound()
        if not hmac.compare_digest(request.headers.get("X-Site-Key", "").encode(), key.encode()):
            return web.json_response({"error": "unauthorized"}, status=401)
        lang = request.query.get("lang", "en")
        request["lang"] = lang if lang in LANGS else "en"
        async with session_factory() as session:
            try:
                return await fn(request, session)
            except SiteError as e:
                return web.json_response({"error": e.code}, status=e.status)

    return wrapper


def _num(value: str | None, code: str, lo: int = 0, hi: int = 10**9) -> int | None:
    if value in (None, ""):
        return None
    if not value.isdigit() or not lo <= int(value) <= hi:
        raise SiteError(400, code)
    return int(value)


async def _bot_username(request: web.Request) -> str:
    return (await request.app[BOT_KEY].me()).username


async def _listed_shop(session: AsyncSession, slug: str) -> Shop:
    shop = await session.scalar(select(Shop).where(Shop.slug == slug, catalog.on_website()))
    if shop is None:
        raise SiteError(404, "shop_not_found")
    return shop


# ---------- numbers and plans ----------
@site_only
async def stats(request, session):
    visible = (
        select(func.count()).select_from(Product).join(Shop, Shop.id == Product.shop_id)
        .where(Product.status == "active", Shop.status == "active")
    )
    return web.json_response({
        "shops": await session.scalar(select(func.count()).select_from(Shop).where(Shop.status == "active")),
        "products": await session.scalar(visible),
        "delivered": await session.scalar(select(func.count()).select_from(Order).where(Order.status == "delivered")),
    })


def _limit(n: int) -> int | None:
    """null means unlimited."""
    return None if n >= plans.UNLIMITED else n


@site_only
async def plan_list(request, session):
    return web.json_response({
        "plans": [
            {
                "key": p.key, "name": p.name, "price": float(p.price), "products": _limit(p.max_products),
                "posts_per_day": _limit(p.channel_posts_per_day), "helpers": p.max_staff,
                "promotions": p.promotions, "insights": p.insights, "featured": p.featured,
                "offers_per_week": p.broadcasts_per_week,
            }
            for p in await plans.list_plans(session)
        ],
        "boost": {"price": settings.boost_price, "days": settings.boost_days} if settings.boost_price > 0 else None,
    })


# ---------- shop directory ----------
def _product_count():
    return (
        select(func.count()).where(Product.shop_id == Shop.id, Product.status == "active")
        .correlate(Shop).scalar_subquery()
    )


@site_only
async def shops(request, session):
    q = request.query
    page = _num(q.get("page"), "bad_page", 0, 1000) or 0
    category = _num(q.get("category"), "bad_category", 1)
    city = q.get("city", "").strip()[:60]
    text = q.get("q", "").strip()[:60]
    featured = await plans.featured_ids(session)

    query = select(Shop, _product_count()).where(catalog.on_website())
    if city:
        query = query.where(func.lower(Shop.city) == city.lower())
    if category:
        query = query.where(
            select(Product.id).where(Product.shop_id == Shop.id, Product.status == "active",
                                     Product.category_id == category).exists()
        )
    if text:
        query = query.where(Shop.name.ilike("%" + text.replace("%", r"\%").replace("_", r"\_") + "%", escape="\\"))
    rows = (await session.execute(
        query.order_by(*catalog.listing_order(featured)).limit(PAGE + 1).offset(page * PAGE)
    )).all()

    # the filters offer only values that find something
    cities = (await session.scalars(
        select(func.min(Shop.city)).where(catalog.on_website()).group_by(func.lower(Shop.city))
        .order_by(func.lower(Shop.city))
    )).all()
    listed_ids = select(Shop.id).where(catalog.on_website())
    cats = (await session.scalars(
        select(Category).where(Category.id.in_(
            select(Product.category_id).where(Product.status == "active", Product.shop_id.in_(listed_ids))
        )).order_by(Category.id)
    )).all()
    return web.json_response({
        "shops": [{**shop_json(s, featured), "products": n} for s, n in rows[:PAGE]],
        "has_more": len(rows) > PAGE,
        "cities": list(cities),
        "categories": [{"id": c.id, "name": catalog.cat_name(c, request["lang"])} for c in cats],
    })


@site_only
async def shop_detail(request, session):
    shop = await _listed_shop(session, request.match_info["slug"])
    featured = await plans.featured_ids(session)
    return web.json_response({
        "shop": shop_json(shop, featured),
        "profile": await shop_profile_json(session, shop),
        "categories": [
            {"id": c.id, "name": catalog.cat_name(c, request["lang"])}
            for c in await catalog.shop_categories(session, shop.id)
        ],
        "deals": [{"min_qty": d.min_qty, "percent": d.percent} for d in await deals.tiers(session, shop)],
        "free_delivery_over": float(shop.free_delivery_over) if shop.free_delivery_over is not None else None,
        "cash_on_delivery": shop.accept_cod,
        "link": catalog.shop_link(await _bot_username(request), shop.slug),
    })


@site_only
async def shop_products(request, session):
    shop = await _listed_shop(session, request.match_info["slug"])
    q = request.query
    found = await search.find(
        session, q.get("q", ""), shop_id=shop.id, category_id=_num(q.get("category"), "bad_category", 1),
        page=_num(q.get("page"), "bad_page", 0, 1000) or 0, size=PAGE, record_miss=True,
    )
    rows, more = [p for p, _s in found.items], found.more
    sold = await social_proof.sold_counts(session, [p.id for p in rows])
    return web.json_response({"items": [product_json(p, sold.get(p.id, 0)) for p in rows], "has_more": more})


@site_only
async def product_detail(request, session):
    pid = request.match_info["pid"]  # anything that isn't a positive id simply doesn't exist
    p = await catalog.visible_product(session, int(pid)) if pid.isdigit() and 0 < int(pid) < 10**9 else None
    shop = await session.scalar(select(Shop).where(Shop.id == p.shop_id, catalog.on_website())) if p else None
    if shop is None:
        raise SiteError(404, "product_not_found")
    sold = await social_proof.sold_counts(session, [p.id])
    username = await _bot_username(request)
    return web.json_response({
        "product": product_json(p, sold.get(p.id, 0)),
        "shop": shop_json(shop, await plans.featured_ids(session)),
        "link": catalog.product_link(username, p.id),
        "shop_link": catalog.shop_link(username, shop.slug),
    })


@site_only
async def sitemap(request, session):
    listed = select(Shop.id).where(catalog.on_website())
    return web.json_response({
        "shops": list((await session.scalars(select(Shop.slug).where(catalog.on_website()).order_by(Shop.id))).all()),
        "products": list((await session.scalars(
            select(Product.id).where(Product.status == "active", Product.shop_id.in_(listed))
            .order_by(Product.id.desc()).limit(SITEMAP_MAX)
        )).all()),
    })


@site_only
async def referrer(request, session):
    """A seller's invitation page. Any active shop: its referral link works in the bot whether or not the shop is
    listed on the website, and the page shows only the shop's name and city."""
    shop = await catalog.get_shop_by_slug(session, request.match_info["slug"])
    if shop is None or shop.status != "active":
        raise SiteError(404, "shop_not_found")
    return web.json_response({
        "name": shop.name, "city": shop.city,
        "link": f"https://t.me/{await _bot_username(request)}?start=ref_{shop.slug}",
    })


# ---------- help requests ----------
HELP_FIELDS = {"name": (1, 80), "contact": (3, 80), "sells": (0, 200), "city": (0, 60)}


@site_only
async def notify(request, session):
    """A trader asked for help setting up a shop: tell the admins on Telegram."""
    try:
        body = await request.json()
    except Exception:
        raise SiteError(400, "bad_json")
    if not isinstance(body, dict):
        raise SiteError(400, "bad_json")
    values = {}
    for name, (lo, hi) in HELP_FIELDS.items():
        v = " ".join(str(body.get(name) or "").split())
        if not lo <= len(v) <= hi:
            raise SiteError(400, name)
        values[name] = v
    text = "\n".join([
        "🌐 <b>Help request from the website</b>",
        f"Name: {esc(values['name'])}",
        f"Contact: {esc(values['contact'])}",
        f"Sells: {esc(values['sells']) or '-'}",
        f"City: {esc(values['city']) or '-'}",
    ])
    sent = 0
    for admin in settings.admin_id_set:
        try:
            await request.app[BOT_KEY].send_message(admin, text)
            sent += 1
        except Exception:
            log.warning("help request not delivered to admin %s", admin, exc_info=True)
    if not sent:
        raise SiteError(502, "not_delivered")
    return web.json_response({"sent": sent})


def register(app: web.Application) -> None:
    r = app.router
    r.add_get("/api/site/stats", stats)
    r.add_get("/api/site/plans", plan_list)
    r.add_get("/api/site/shops", shops)
    r.add_get("/api/site/shops/{slug}", shop_detail)
    r.add_get("/api/site/shops/{slug}/products", shop_products)
    r.add_get("/api/site/products/{pid}", product_detail)
    r.add_get("/api/site/sitemap", sitemap)
    r.add_get("/api/site/referrer/{slug}", referrer)
    r.add_post("/api/site/notify", notify)
