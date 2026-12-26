"""Seller plans. Buyers pay sellers directly, so the platform earns from subscriptions that sellers pay to
the platform's own accounts (settings.platform_accounts) using the same reference-verification pipeline."""

import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import false, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.utils import norm_phone
from app.models import Payment, Plan, Product, Shop, SubscriptionInvoice, User
from app.payments.base import PROVIDERS, Outcome, normalize_ref
from app.services import payments as pay
from app.services.entitlements import effective_plan, is_paid_active
from app.services.payments import SubmitResult, utcnow

log = logging.getLogger(__name__)

PLAN_DAYS = 30
REMIND_DAYS = 3
UNLIMITED = 10_000
# key, name, price ETB / 30 days, products, featured, helpers, channel posts / 24 h, promotions, insights,
# messages to past buyers / 7 days
DEFAULT_PLANS = [
    ("free", "Free", 0, 10, False, 0, 3, False, False, 0),
    ("basic", "Basic", 300, 100, False, 1, 30, True, True, 1),
    ("pro", "Pro", 800, UNLIMITED, True, 3, UNLIMITED, True, True, 3),
]


BOOST = "boost"  # the key under which featured placement is bought on its own


@dataclass(frozen=True)
class Offer:
    """Something a seller can pay the platform for: a plan (30 days) or featured placement (settings.boost_days)."""
    kind: str  # plan | boost
    key: str  # the plan's key, or BOOST
    amount: Decimal
    days: int
    plan: Plan | None = None


async def offer(session: AsyncSession, key: str) -> Offer | None:
    if key == BOOST:
        return Offer("boost", BOOST, Decimal(settings.boost_price), settings.boost_days) if settings.boost_price > 0 else None
    plan = await get_plan(session, key)
    return Offer("plan", plan.key, plan.price, PLAN_DAYS, plan) if plan and plan.price > 0 else None


def featured_until(shop: Shop) -> datetime | None:
    """The end of bought featured placement, if it is running."""
    return shop.featured_until if shop.featured_until and shop.featured_until > utcnow() else None


async def can_boost(session: AsyncSession, shop: Shop) -> bool:
    """Offered unless switched off, or the shop's plan already lists it first."""
    return settings.boost_price > 0 and not (await effective_plan(session, shop)).featured


@dataclass(frozen=True)
class PlatformAccount:
    idx: int
    provider: str
    number: str
    holder: str
    label: str = ""


def read_platform_accounts(raw: str) -> tuple[list[PlatformAccount], list[str]]:
    """Parse PLATFORM_ACCOUNTS ("provider|number|holder[|label]" entries separated by ";").
    Returns the usable accounts and one problem description per entry that was dropped."""
    out: list[PlatformAccount] = []
    problems: list[str] = []
    chunks = [c for c in raw.split(";") if c.strip()]
    for pos, chunk in enumerate(chunks, 1):
        parts = [p.strip() for p in chunk.split("|")]
        key = parts[0].lower()
        if key not in PROVIDERS:
            problems.append(
                f"entry {pos}: unknown provider {parts[0]!r}, use one of {', '.join(PROVIDERS)}"
            )
            continue
        if len(parts) < 3 or not parts[2]:
            problems.append(f"entry {pos} ({key}): needs provider|number|account holder name")
            continue
        if PROVIDERS[key].wallet:
            phone = norm_phone(parts[1])
            number = phone.lstrip("+") if phone else re.sub(r"\D", "", parts[1])
        else:
            number = re.sub(r"\D", "", parts[1])
        if not number:
            problems.append(f"entry {pos} ({key}): the number has no digits")
            continue
        out.append(
            PlatformAccount(len(out), key, number, parts[2], parts[3] if len(parts) > 3 else "")
        )
    return out, problems


def platform_accounts() -> list[PlatformAccount]:
    return read_platform_accounts(settings.platform_accounts)[0]


def check_platform_accounts() -> None:
    """Log at startup what is wrong with PLATFORM_ACCOUNTS, so a typo does not silently disable plan payments."""
    accounts, problems = read_platform_accounts(settings.platform_accounts)
    for problem in problems:
        log.warning("PLATFORM_ACCOUNTS %s; this entry is ignored", problem)
    if not accounts:
        log.warning("PLATFORM_ACCOUNTS has no usable account: shops cannot pay for plans")


def limit_label(limit: int) -> str:
    return "∞" if limit >= UNLIMITED else str(limit)


# ---------- plan catalogue ----------
async def seed_plans(session: AsyncSession) -> None:
    if (await session.execute(select(Plan.key).limit(1))).first():
        return
    session.add_all(
        Plan(key=k, name=n, price=Decimal(p), max_products=m, featured=f, max_staff=st, channel_posts_per_day=cp,
             promotions=pr, insights=ins, broadcasts_per_week=bc)
        for k, n, p, m, f, st, cp, pr, ins, bc in DEFAULT_PLANS
    )


async def list_plans(session: AsyncSession) -> list[Plan]:
    return list((await session.scalars(select(Plan).order_by(Plan.price))).all())


async def get_plan(session: AsyncSession, key: str) -> Plan | None:
    return await session.get(Plan, key)


# ---------- what a shop is entitled to right now ----------
async def product_quota(session: AsyncSession, shop: Shop) -> tuple[int, int]:
    count = await session.scalar(
        select(func.count()).select_from(Product).where(Product.shop_id == shop.id)
    )
    return count, (await effective_plan(session, shop)).max_products


async def can_add_product(session: AsyncSession, shop: Shop) -> tuple[bool, int, int]:
    used, limit = await product_quota(session, shop)
    return used < limit, used, limit


async def featured_ids(session: AsyncSession) -> set[int]:
    """Shops listed first: on a plan with featured placement, or having bought it on its own."""
    keys = (await session.scalars(select(Plan.key).where(Plan.featured.is_(True)))).all()
    now = utcnow()
    on_plan = Shop.plan_key.in_(keys) & (Shop.plan_expires_at > now) if keys else false()
    return set((await session.scalars(
        select(Shop.id).where(Shop.status == "active", or_(on_plan, Shop.featured_until > now))
    )).all())


def activate(shop: Shop, plan: Plan, days: int = PLAN_DAYS) -> datetime:
    """Start (or extend, when renewing the same plan) a paid period."""
    now = utcnow()
    renewing = (
        shop.plan_key == plan.key
        and shop.plan_expires_at
        and shop.plan_expires_at > now
    )
    shop.plan_key = plan.key
    shop.plan_expires_at = (shop.plan_expires_at if renewing else now) + timedelta(
        days=days
    )
    shop.plan_reminded = False
    return shop.plan_expires_at


# ---------- buying a plan ----------
async def create_invoice(
    session: AsyncSession, shop: Shop, what: Offer, acct: PlatformAccount
) -> SubscriptionInvoice:
    inv = SubscriptionInvoice(
        shop_id=shop.id,
        kind=what.kind,
        plan_key=what.key if what.kind == "plan" else "",
        amount=what.amount,
        days=what.days,
        provider=acct.provider,
        label=acct.label,
        account_number=acct.number,
        holder_name=acct.holder,
        created_at=utcnow(),
    )
    session.add(inv)
    await session.flush()
    return inv


async def submit_invoice_proof(
    session: AsyncSession,
    inv: SubscriptionInvoice,
    reference: str,
    screenshot_file_id: str | None = None,
) -> SubmitResult:
    """Same checks as order payments (format, one-time reference, receipt lookup); an inconclusive check goes to an admin."""
    info = PROVIDERS[inv.provider]
    ref = normalize_ref(reference)
    if not info.ref_re.match(ref):
        return SubmitResult("bad_format")
    rejected = await session.scalar(
        select(func.count())
        .select_from(Payment)
        .where(Payment.invoice_id == inv.id, Payment.status == "rejected")
    )
    if rejected >= settings.max_proof_attempts:
        return SubmitResult("too_many")
    existing = await session.scalar(
        select(Payment).where(
            Payment.provider == inv.provider,
            Payment.reference == ref,
            Payment.status != "rejected",
        )
    )
    if existing:
        return SubmitResult("already" if existing.invoice_id == inv.id else "duplicate")

    result = await pay.verify_reference(
        inv, ref, inv
    )  # an invoice quacks like both the account and the order
    status = {
        Outcome.VERIFIED: "verified",
        Outcome.UNAVAILABLE: "pending_admin",
        Outcome.REJECTED: "rejected",
    }[result.outcome]
    payment = Payment(
        order_id=None,
        invoice_id=inv.id,
        provider=inv.provider,
        reference=ref,
        status=status,
        verified_by="auto" if status == "verified" else None,
        reason=result.reason,
        amount_verified=result.receipt.amount if result.receipt else None,
        receipt=result.receipt.snapshot()
        if result.receipt
        else {"note": result.reason},
        screenshot_file_id=screenshot_file_id,
    )
    try:
        async with session.begin_nested():
            session.add(payment)
            await session.flush()
    except IntegrityError:
        return SubmitResult("duplicate")

    if result.outcome == Outcome.VERIFIED:
        referrer = await invoice_paid(session, inv)
        return SubmitResult("verified", payment, referrer=referrer)
    if result.outcome == Outcome.UNAVAILABLE:
        inv.status = "review"
        return SubmitResult("needs_admin", payment, result.reason)
    return SubmitResult("rejected", payment, result.reason)


async def admin_decide(
    session: AsyncSession, payment: Payment, approve: bool
) -> tuple[Shop, Shop | None] | None:
    """Admin verdict on a plan payment the auto-check couldn't decide: (shop, referrer rewarded by it).
    None if it was already handled."""
    if payment.status != "pending_admin":
        return None
    inv = await session.get(SubscriptionInvoice, payment.invoice_id)
    shop = await session.get(Shop, inv.shop_id)
    referrer = None
    if approve:
        payment.status, payment.verified_by = "admin_approved", "admin"
        referrer = await invoice_paid(session, inv)
    else:
        payment.status, payment.reason, inv.status = (
            "rejected",
            "admin_denied",
            "awaiting",
        )
    return shop, referrer


REFERRAL_DAYS = 30


async def invoice_paid(session: AsyncSession, inv: SubscriptionInvoice) -> Shop | None:
    """An invoice is paid. Featured placement starts, or is extended from its current end. A plan starts or is
    extended; on the shop's first paid plan, the shop that referred it gets REFERRAL_DAYS: added to its running
    paid plan, or as Basic if it is on Free. Returns that referrer, if any."""
    inv.status = "paid"
    shop = await session.get(Shop, inv.shop_id)
    if inv.kind == "boost":
        shop.featured_until = (featured_until(shop) or utcnow()) + timedelta(days=inv.days)
        return None
    activate(shop, await get_plan(session, inv.plan_key), inv.days)
    if shop.referred_by_shop_id is None or shop.referral_rewarded:
        return None
    referrer = await session.get(Shop, shop.referred_by_shop_id)
    shop.referral_rewarded = True
    if referrer is None or referrer.status != "active":
        return None
    if is_paid_active(referrer):
        referrer.plan_expires_at += timedelta(days=REFERRAL_DAYS)
    else:
        activate(referrer, await get_plan(session, "basic"), REFERRAL_DAYS)
    return referrer


# ---------- periodic notices ----------
async def plan_notices(session: AsyncSession) -> list[tuple[int, str, str, str, int]]:
    """Downgrade expired plans and find shops to remind. -> [(telegram_id, lang, 'soon'|'expired', plan_name, days_left)]"""
    now, out = utcnow(), []
    rows = (
        await session.execute(
            select(Shop, User)
            .join(User, User.id == Shop.owner_id)
            .where(Shop.plan_key != "free", Shop.plan_expires_at.is_not(None))
        )
    ).all()
    for shop, owner in rows:
        plan = await get_plan(session, shop.plan_key)
        name = plan.name if plan else shop.plan_key
        if shop.plan_expires_at <= now:
            shop.plan_key, shop.plan_expires_at = "free", None
            out.append((owner.telegram_id, owner.language or "en", "expired", name, 0))
        elif (
            shop.plan_expires_at - now <= timedelta(days=REMIND_DAYS)
            and not shop.plan_reminded
        ):
            shop.plan_reminded = True
            out.append(
                (
                    owner.telegram_id,
                    owner.language or "en",
                    "soon",
                    name,
                    max(1, (shop.plan_expires_at - now).days),
                )
            )
    return out
