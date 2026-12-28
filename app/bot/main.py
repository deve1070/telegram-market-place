import asyncio
import logging
import time

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.redis import RedisStorage
from aiogram.types import ErrorEvent, MenuButtonWebApp, WebAppInfo
from aiohttp import web

from app.bot import delivery as delivery_tg
from app.bot import server
from app.bot import dispatch as dispatch_tg
from app.bot.handlers import (
    admin,
    adminpanel,
    broadcasts,
    buyer,
    channels,
    couriers,
    delivery,
    inline,
    payments,
    plans,
    questions,
    reports,
    reviews,
    seller,
    start,
    verification,
)
from app.bot.handlers import search as search_h
from app.bot.middlewares.core import DbSessionMiddleware, UserMiddleware
from app.bot.middlewares.throttle import ThrottleMiddleware
from app.core.config import settings
from app.core.db import init_db, session_factory
from app.i18n import t
from app.services import alerts, backup, events, flash_sales, insights, jobs, semantic
from app.services import broadcasts as broadcasts_svc
from app.services import channels as channels_svc
from app.services import dispatch as dispatch_svc
from app.services import payments as pay_svc
from app.services import plans as plans_svc
from app.services.catalog import seed_categories

log = logging.getLogger("market")
# order matters: menu/start first so menu buttons always win over FSM text steps
ROUTERS = [start.router, admin.router, adminpanel.router, verification.router, seller.router, channels.router,
           broadcasts.router, payments.router, delivery.router, couriers.router, plans.router, reviews.router, reports.router,
           questions.router, inline.router, buyer.router,
           search_h.router]  # last: it takes any plain text no other handler wanted
_last_alert = 0.0


async def expire_unpaid_orders(bot: Bot) -> None:
    """Cancel unpaid online orders past their payment window (their stock goes back)."""
    async with session_factory() as s:
        expired = await pay_svc.expire_unpaid(s)
        await s.commit()
    for tg_id, lang, code in expired:
        try:
            await bot.send_message(tg_id, t("order_expired", lang, code=code))
        except Exception:
            pass


async def send_plan_notices(bot: Bot) -> None:
    """Plan ending soon / plan ended (the shop moves to Free)."""
    async with session_factory() as s:
        notices = await plans_svc.plan_notices(s)
        free = await plans_svc.get_plan(s, "free")
        await s.commit()
    for tg_id, lang, kind, name, days in notices:
        try:
            msg = (
                t("plan_soon", lang, plan=name, days=days)
                if kind == "soon"
                else t(
                    "plan_expired",
                    lang,
                    plan=name,
                    limit=plans_svc.limit_label(free.max_products if free else 10),
                )
            )
            await bot.send_message(tg_id, msg)
        except Exception:
            pass


# Run once a minute, in this order. Each task is separate: one that fails is logged and the others still run.
async def end_flash_sales(bot: Bot) -> None:
    """Flash sales whose time is up go back to their old prices (before the channel posts are synced)."""
    async with session_factory() as s:
        await flash_sales.end_due(s)
        await s.commit()


async def sync_channel_posts(bot: Bot) -> None:
    """Edit channel posts whose product changed (sold out, back in stock, new price, hidden)."""
    async with session_factory() as s:
        await channels_svc.sync_posts(bot, s)
        await s.commit()


async def buyer_messages(bot: Bot) -> None:
    """Back-in-stock alerts and cart reminders."""
    async with session_factory() as s:
        await alerts.send_back_in_stock(bot, s)
        await alerts.send_cart_reminders(bot, s)
        await s.commit()


async def customer_messages(bot: Bot) -> None:
    """Shops' messages to their past buyers, in batches."""
    async with session_factory() as s:
        await broadcasts_svc.run(bot, s)
        await s.commit()


async def seller_insights(bot: Bot) -> None:
    """Low-stock alerts, and the weekly summary on Monday morning."""
    async with session_factory() as s:
        await insights.low_stock_alerts(bot, s)
        await s.commit()
    async with session_factory() as s:
        await insights.weekly_summaries(bot, s)
        await s.commit()


async def delivery_follow_up(bot: Bot) -> None:
    """Remind buyers of reported deliveries, confirm them after 3 days, send old problems to the admins."""
    await delivery_tg.follow_up(bot, session_factory)


async def embed_products(bot: Bot) -> None:
    """Give new and edited products their meaning vector (app/services/semantic.py), up to 96 a minute."""
    async with session_factory() as s:
        await semantic.embed_pending(s)
        await s.commit()


async def anonymize_old_events(bot: Bot) -> None:
    """Once a day: buyer events older than events.PERSONAL_DAYS lose the buyer (app/services/events.py)."""
    async with session_factory() as s:
        now = jobs.utcnow()
        if await jobs.claim(s, "anonymize_events", jobs.daily_slot(now, 1), now):
            await events.anonymize_old(s)
        await s.commit()


async def courier_no_taker(bot: Bot) -> None:
    """Orders offered to couriers 5 minutes ago that nobody accepted: the shop is told, with buttons to offer again
    or get the courier link."""
    async with session_factory() as s:
        due = await dispatch_svc.no_taker_due(s)
        await s.commit()
        for o in due:
            await dispatch_tg.tell_shop(bot, s, o, "seller_no_taker", kb=lambda lang, o=o: dispatch_tg.no_taker_kb(o, lang),
                                        minutes=int(dispatch_svc.NO_TAKER_AFTER.total_seconds() // 60))


BACKGROUND_TASKS = [expire_unpaid_orders, courier_no_taker, send_plan_notices, end_flash_sales, sync_channel_posts, buyer_messages, customer_messages,
                    seller_insights, backup.daily_backup, anonymize_old_events,
                    embed_products, delivery_follow_up]


async def background_loop(bot: Bot) -> None:
    while True:
        for task in BACKGROUND_TASKS:
            try:
                await task(bot)
            except Exception:
                log.exception("background task %s failed", task.__name__)
        await asyncio.sleep(60)


async def on_error(event: ErrorEvent, bot: Bot) -> bool:
    """Log every unhandled error and tell the admins (at most one alert per minute, so a bug can't flood you)."""
    global _last_alert
    log.error("unhandled error: %r", event.exception, exc_info=event.exception)
    if time.monotonic() - _last_alert > 60:
        _last_alert = time.monotonic()
        for admin_id in settings.admin_id_set:
            try:
                await bot.send_message(
                    admin_id,
                    f"⚠️ Bot error: <code>{type(event.exception).__name__}</code>: "
                    f"{str(event.exception)[:300]!r}\nSee: docker compose logs bot",
                    parse_mode="HTML",
                )
            except Exception:
                pass
    return True


def build_dispatcher(storage=None) -> Dispatcher:
    storage = storage or RedisStorage.from_url(settings.redis_url)
    dp = Dispatcher(storage=storage)
    if getattr(storage, "redis", None) is not None:
        # throttle first: flooding users are dropped before any database work happens
        dp.update.outer_middleware(
            ThrottleMiddleware(
                storage.redis,
                settings.throttle_limit,
                settings.throttle_window,
                exempt=settings.admin_id_set,
            )
        )
    dp.update.outer_middleware(DbSessionMiddleware())
    dp.update.outer_middleware(UserMiddleware())
    dp.include_routers(*ROUTERS)
    dp.errors.register(on_error)
    return dp


async def prepare_database() -> None:
    await init_db()
    async with session_factory() as s:
        await seed_categories(s)
        await plans_svc.seed_plans(s)
        await s.commit()


def make_bot() -> Bot:
    return Bot(
        settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML)
    )


async def run_polling() -> None:
    """Development: long polling. NOTE: this deletes any webhook set for the token, so never run it with the
    production bot's token while production is live; use a separate test bot from @BotFather."""
    await prepare_database()
    bot, dp = make_bot(), build_dispatcher()
    await bot.delete_webhook(drop_pending_updates=True)
    asyncio.create_task(background_loop(bot))
    await dp.start_polling(bot)


def run_webhook() -> None:
    server.validate_webhook_settings()
    bot, dp = make_bot(), build_dispatcher()
    url = f"{settings.webhook_base_url.rstrip('/')}{server.webhook_path()}"

    async def set_hook(bot: Bot) -> None:
        await bot.set_webhook(
            url,
            secret_token=settings.webhook_secret,
            allowed_updates=dp.resolve_used_update_types(),
            drop_pending_updates=False,
        )  # keep queued updates across restarts
        log.info("webhook registered for %s", settings.webhook_base_url)
        if (
            settings.webapp_url
        ):  # Telegram's own menu button next to the message box opens the storefront
            try:
                await bot.set_chat_menu_button(
                    menu_button=MenuButtonWebApp(
                        text="🛍 Shop", web_app=WebAppInfo(url=settings.webapp_url)
                    )
                )
            except Exception:
                log.warning("could not set the Mini App menu button", exc_info=True)

    dp.startup.register(set_hook)
    app = server.create_app(
        bot,
        dp,
        secret=settings.webhook_secret,
        path=server.webhook_path(),
        on_start=prepare_database,
        background=background_loop,
    )
    web.run_app(app, host=settings.web_host, port=settings.web_port, access_log=None)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    plans_svc.check_platform_accounts()
    if settings.webhook_base_url:
        run_webhook()
    else:
        asyncio.run(run_polling())


if __name__ == "__main__":
    main()
