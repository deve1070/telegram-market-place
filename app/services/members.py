"""Who works for a shop. The owner manages money, plan, staff and shop settings; staff handle orders, products,
payment confirmations and buyer questions. Notifications about the shop's work go to every member.

Couriers are not members: they are on the shop's courier list (ShopCourier), get offers for packed orders (see
services.dispatch) and can be couriers for several shops. They join through the same one-time invite links as staff."""

import logging
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from aiogram import Bot
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Shop, ShopCourier, ShopMember, StaffInvite, User
from app.services import reviews
from app.services.entitlements import NotInPlan, effective_plan

log = logging.getLogger(__name__)
INVITE_VALID = timedelta(hours=48)
MAX_COURIERS = 10  # per shop, on every plan
ROLES = ("staff", "courier")


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


@dataclass
class Membership:
    shop: Shop
    role: str  # owner | staff

    @property
    def is_owner(self) -> bool:
        return self.role == "owner"


async def get_membership(session: AsyncSession, user_id: int) -> Membership | None:
    row = (
        await session.execute(
            select(Shop, ShopMember.role)
            .join(ShopMember, ShopMember.shop_id == Shop.id)
            .where(ShopMember.user_id == user_id)
        )
    ).first()
    return Membership(row[0], row[1]) if row else None


async def is_member(session: AsyncSession, shop_id: int, user_id: int) -> bool:
    return bool(
        await session.scalar(
            select(ShopMember.id).where(ShopMember.shop_id == shop_id, ShopMember.user_id == user_id)
        )
    )


async def list_members(session: AsyncSession, shop_id: int) -> list[tuple[User, str]]:
    """Owner first, then staff in the order they joined."""
    rows = await session.execute(
        select(User, ShopMember.role)
        .join(ShopMember, ShopMember.user_id == User.id)
        .where(ShopMember.shop_id == shop_id)
        .order_by(ShopMember.role != "owner", ShopMember.id)
    )
    return [(u, r) for u, r in rows.all()]


async def check_staff_room(session: AsyncSession, shop: Shop) -> None:
    """NotInPlan("staff") when the shop already has as many helpers as its plan allows."""
    plan = await effective_plan(session, shop)
    staff = await session.scalar(
        select(func.count()).select_from(ShopMember).where(ShopMember.shop_id == shop.id, ShopMember.role == "staff")
    )
    if staff >= plan.max_staff:
        raise NotInPlan("staff", plan, plan.max_staff)


class CourierListFull(ValueError):
    """The shop already has MAX_COURIERS couriers."""


async def check_courier_room(session: AsyncSession, shop: Shop) -> None:
    n = await session.scalar(select(func.count()).select_from(ShopCourier).where(ShopCourier.shop_id == shop.id))
    if n >= MAX_COURIERS:
        raise CourierListFull()


async def create_invite(session: AsyncSession, shop: Shop, role: str) -> str:
    """A one-time link token for a helper (role "staff": NotInPlan when the plan has no room) or a courier
    ("courier": CourierListFull when the list is full)."""
    assert role in ROLES
    await (check_staff_room if role == "staff" else check_courier_room)(session, shop)
    token = secrets.token_urlsafe(12)  # 16 URL-safe characters; fits Telegram's 64-character start payload
    session.add(StaffInvite(token=token, shop_id=shop.id, role=role, expires_at=utcnow() + INVITE_VALID))
    await session.flush()
    return token


class InviteError(ValueError):
    """code: invalid | expired | used | full (no room any more) | member (staff: the person already belongs to a
    shop) | already (courier: already on this shop's list)"""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


async def accept_invite(session: AsyncSession, token: str, user: User, role: str) -> Shop:
    """Joins the user to the invite's shop as staff or as a courier. role comes from the link (staff_ / courier_);
    a token made for the other role is invalid."""
    inv = await session.scalar(select(StaffInvite).where(StaffInvite.token == token).with_for_update())
    if inv is None or inv.role != role:
        raise InviteError("invalid")
    if inv.used_by is not None:
        raise InviteError("used")
    if inv.expires_at < utcnow():
        raise InviteError("expired")
    shop = await session.get(Shop, inv.shop_id)
    if role == "staff":
        if await get_membership(session, user.id):
            raise InviteError("member")
        try:  # the plan may have changed (or other helpers joined) since the link was made
            await check_staff_room(session, shop)
        except NotInPlan:
            raise InviteError("full")
        session.add(ShopMember(shop_id=shop.id, user_id=user.id, role="staff"))
        await reviews.hide_member_reviews(session, shop.id, user.id)
    else:
        if await courier_of(session, shop.id, user.id):
            raise InviteError("already")
        try:
            await check_courier_room(session, shop)
        except CourierListFull:
            raise InviteError("full")
        session.add(ShopCourier(shop_id=shop.id, user_id=user.id))
    inv.used_by = user.id
    await session.flush()
    return shop


async def remove_staff(session: AsyncSession, shop_id: int, user_id: int) -> bool:
    """Removes a staff member (never the owner). Also used when staff leave on their own."""
    m = await session.scalar(
        select(ShopMember).where(
            ShopMember.shop_id == shop_id, ShopMember.user_id == user_id, ShopMember.role == "staff"
        )
    )
    if m is None:
        return False
    await session.delete(m)
    await session.flush()
    return True


async def notify(bot: Bot, session: AsyncSession, shop_id: int, send) -> int:
    """Call `send(telegram_id, lang)` for every member; one unreachable member doesn't stop the others.
    Returns how many were reached."""
    reached = 0
    for u, _role in await list_members(session, shop_id):
        try:
            await send(u.telegram_id, u.language or "en")
            reached += 1
        except Exception:
            log.warning("could not reach shop member %s", u.telegram_id, exc_info=True)
    return reached


async def active_membership(session: AsyncSession, user_id: int, owner_only: bool = False) -> Membership | None:
    """The user's membership if their shop is active (and they own it, with owner_only)."""
    m = await get_membership(session, user_id)
    if m is None or m.shop.status != "active" or (owner_only and not m.is_owner):
        return None
    return m


# ---------------- couriers ----------------
async def courier_of(session: AsyncSession, shop_id: int, user_id: int) -> ShopCourier | None:
    return await session.scalar(
        select(ShopCourier).where(ShopCourier.shop_id == shop_id, ShopCourier.user_id == user_id))


async def list_couriers(session: AsyncSession, shop_id: int) -> list[tuple[User, ShopCourier]]:
    """The shop's couriers in the order they joined."""
    rows = await session.execute(
        select(User, ShopCourier).join(ShopCourier, ShopCourier.user_id == User.id)
        .where(ShopCourier.shop_id == shop_id).order_by(ShopCourier.id))
    return [(u, c) for u, c in rows.all()]


async def courier_shops(session: AsyncSession, user_id: int) -> list[tuple[Shop, ShopCourier]]:
    """The shops this user delivers for."""
    rows = await session.execute(
        select(Shop, ShopCourier).join(ShopCourier, ShopCourier.shop_id == Shop.id)
        .where(ShopCourier.user_id == user_id).order_by(ShopCourier.id))
    return [(s, c) for s, c in rows.all()]


async def remove_courier(session: AsyncSession, shop_id: int, user_id: int) -> bool:
    """The owner removes a courier, or the courier leaves. False if they weren't on the list."""
    c = await courier_of(session, shop_id, user_id)
    if c is None:
        return False
    await session.delete(c)
    await session.flush()
    return True
