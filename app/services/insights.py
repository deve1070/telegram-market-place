"""What sellers learn about their shop without asking: low-stock alerts, the weekly summary, view counts, and the
order export (a CSV file sent to the chat)."""

import csv
import io
from datetime import datetime, timedelta

from aiogram import Bot
from aiogram.types import BufferedInputFile
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.utils import esc, etb
from app.i18n import t
from app.models import Order, OrderItem, Product, ProductVariant, Shop, User
from app.services import events, jobs, members, search
from app.services.orders import SALE_STATUSES
from app.services.entitlements import effective_plan

SUMMARY_WEEKDAY, SUMMARY_HOUR_UTC = 0, 6  # Monday 09:00 in Addis Ababa
MARKET_MISS_MIN = 3  # a search across all shops is shown to sellers once it found nothing this many times in a week
EXPORT_MAX = 5000  # order lines per export file


async def count_view(session: AsyncSession, product_id: int, user_id: int) -> None:
    """A buyer opened a product: the seller's view count, and the buyer's event history."""
    await session.execute(update(Product).where(Product.id == product_id).values(views=Product.views + 1))
    await events.record(session, user_id, product_id, "view")


def _name(p: Product, v: ProductVariant) -> str:
    return f"{p.title} ({v.label})" if v.label else p.title


# ---------------- low stock (background loop) ----------------
async def low_stock_alerts(bot: Bot, session: AsyncSession) -> int:
    """Tell members once when a variant falls to the shop's threshold; it can alert again after a restock."""
    await session.execute(  # restocked above the threshold: may alert again later
        update(ProductVariant)
        .where(ProductVariant.low_alerted.is_(True), ProductVariant.product_id == Product.id,
               Product.shop_id == Shop.id, ProductVariant.stock > Shop.low_stock_at)
        .values(low_alerted=False)
        .execution_options(synchronize_session=False)
    )
    rows = (await session.execute(
        select(ProductVariant, Product, Shop)
        .join(Product, Product.id == ProductVariant.product_id)
        .join(Shop, Shop.id == Product.shop_id)
        .where(ProductVariant.active.is_(True), ProductVariant.low_alerted.is_(False), Product.status == "active",
               Shop.status == "active", ProductVariant.stock <= Shop.low_stock_at)
        .order_by(Shop.id, ProductVariant.stock)
    )).all()
    by_shop: dict[int, list] = {}
    allowed: dict[int, bool] = {}
    for v, p, shop in rows:
        if shop.id not in allowed:
            allowed[shop.id] = (await effective_plan(session, shop)).insights
        if not allowed[shop.id]:
            continue  # not in this shop's plan; left unmarked, so an upgrade brings the alert
        by_shop.setdefault(shop.id, []).append((v, p))
        v.low_alerted = True
    for shop_id, items in by_shop.items():
        lines = "\n".join(f"• {esc(_name(p, v))}: {v.stock}" for v, p in items[:30])

        async def send(chat_id: int, lang: str, lines=lines):
            await bot.send_message(chat_id, t("low_stock", lang, items=lines))

        await members.notify(bot, session, shop_id, send)
    return len(by_shop)


# ---------------- weekly summary (background loop) ----------------
async def _sales(session: AsyncSession, shop_id: int, start: datetime, end: datetime) -> tuple[int, float]:
    row = (await session.execute(
        select(func.count(Order.id), func.coalesce(func.sum(Order.total), 0))
        .where(Order.shop_id == shop_id, Order.status.in_(SALE_STATUSES), Order.created_at >= start, Order.created_at < end)
    )).one()
    return row[0], float(row[1])


async def summary_text(session: AsyncSession, shop: Shop, now: datetime, lang: str) -> str:
    week = now - timedelta(days=7)
    n, revenue = await _sales(session, shop.id, week, now)
    n_prev, revenue_prev = await _sales(session, shop.id, week - timedelta(days=7), week)
    top = (await session.execute(
        select(OrderItem.title, OrderItem.variant_label, func.sum(OrderItem.qty).label("q"))
        .join(Order, Order.id == OrderItem.order_id)
        .where(Order.shop_id == shop.id, Order.status.in_(SALE_STATUSES), Order.created_at >= week)
        .group_by(OrderItem.title, OrderItem.variant_label).order_by(func.sum(OrderItem.qty).desc()).limit(3)
    )).all()
    viewed = (await session.scalars(
        select(Product).where(Product.shop_id == shop.id, Product.views > Product.views_at_summary)
        .order_by((Product.views - Product.views_at_summary).desc()).limit(3)
    )).all()
    low = (await session.execute(
        select(ProductVariant, Product).join(Product, Product.id == ProductVariant.product_id)
        .where(Product.shop_id == shop.id, Product.status == "active", ProductVariant.active.is_(True),
               ProductVariant.stock <= shop.low_stock_at)
        .order_by(ProductVariant.stock).limit(5)
    )).all()

    def change(cur: float, prev: float) -> str:
        if prev == 0:
            return ""
        pct = round((cur - prev) * 100 / prev)
        return f" ({'+' if pct >= 0 else ''}{pct}%)"

    parts = [t("summary_head", lang, shop=esc(shop.name)),
             t("summary_sales", lang, n=n, revenue=etb(revenue), change=change(revenue, revenue_prev), prev=n_prev)]
    if top:
        parts.append(t("summary_top", lang) + "\n" + "\n".join(
            f"• {esc(f'{title} ({label})' if label else title)} × {q}" for title, label, q in top))
    if viewed:
        parts.append(t("summary_viewed", lang) + "\n" + "\n".join(
            f"• {esc(p.title)}: {p.views - p.views_at_summary}" for p in viewed))
    if low:
        parts.append(t("summary_low", lang) + "\n" + "\n".join(f"• {esc(_name(p, v))}: {v.stock}" for v, p in low))
    for key, misses in (("summary_missed", await search.top_misses(session, shop.id)),
                        ("summary_missed_all", await search.top_misses(session, None, limit=3, at_least=MARKET_MISS_MIN))):
        if misses:
            parts.append(t(key, lang) + "\n" + "\n".join(f"• {esc(q)}: {n}" for q, n in misses))
    return "\n\n".join(parts)


async def weekly_summaries(bot: Bot, session: AsyncSession) -> int:
    now = jobs.utcnow()
    if not await jobs.claim(session, "weekly_summary", jobs.weekly_slot(now, SUMMARY_WEEKDAY, SUMMARY_HOUR_UTC), now):
        return 0
    await session.commit()  # claimed: runs once even if sending fails part-way
    await search.forget_old_misses(session)
    shops = (await session.scalars(select(Shop).where(Shop.status == "active"))).all()
    sent = 0
    for shop in shops:
        if not (await effective_plan(session, shop)).insights:
            continue
        texts: dict[str, str] = {}

        async def send(chat_id: int, lang: str, shop=shop, texts=texts):
            if lang not in texts:
                texts[lang] = await summary_text(session, shop, now, lang)
            await bot.send_message(chat_id, texts[lang])

        sent += await members.notify(bot, session, shop.id, send)
        await session.execute(  # next week's "most viewed" counts from here
            update(Product).where(Product.shop_id == shop.id).values(views_at_summary=Product.views)
        )
    return sent


# ---------------- order export ----------------
EXPORT_COLUMNS = ["date_utc", "order", "status", "payment", "payment_status", "buyer", "phone", "address",
                  "delivery_zone", "item", "variant", "qty", "unit_price", "line_total", "quantity_deal", "discount_code",
                  "discount", "delivery_fee", "order_total"]


async def export_csv(session: AsyncSession, shop_id: int) -> tuple[bytes, int]:
    """(CSV bytes, order lines). One row per order line, newest first. UTF-8 with a byte-order mark so spreadsheet
    programs show Amharic correctly."""
    rows = (await session.execute(
        select(Order, OrderItem, User).join(OrderItem, OrderItem.order_id == Order.id)
        .join(User, User.id == Order.buyer_id).where(Order.shop_id == shop_id)
        .order_by(Order.id.desc(), OrderItem.id).limit(EXPORT_MAX)
    )).all()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(EXPORT_COLUMNS)
    for o, i, u in rows:
        w.writerow([o.created_at.strftime("%Y-%m-%d %H:%M"), o.code, o.status, o.payment_method, o.payment_status,
                    u.name, o.phone, o.address_text, o.delivery_zone or "", i.title, i.variant_label, i.qty,
                    f"{i.price:.2f}", f"{i.price * i.qty:.2f}", f"{o.deal_discount:.2f}", o.discount_code or "", f"{o.discount:.2f}",
                    f"{o.delivery_fee:.2f}", f"{o.total:.2f}"])
    return ("\ufeff" + buf.getvalue()).encode("utf-8"), len(rows)


async def send_export(bot: Bot, session: AsyncSession, shop: Shop, chat_id: int, lang: str) -> int:
    data, n = await export_csv(session, shop.id)
    name = f"{shop.slug}-orders-{jobs.utcnow():%Y-%m-%d}.csv"
    await bot.send_document(chat_id, BufferedInputFile(data, filename=name), caption=t("export_caption", lang, n=n))
    return n
