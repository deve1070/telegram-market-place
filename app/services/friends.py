"""Invite a friend.

A shop that offers it sets a reward (Shop.friend_reward_kind and friend_reward_value, e.g. 10%). A buyer with a
delivered order there gets a personal link (/start f_<token>). A friend with no orders in that shop who opens the
link gets a personal one-use code (DiscountCode.user_id = the friend), filled in at checkout. When the friend's
first order there is delivered, the inviter gets the same reward as a personal code. Rewarding at delivery, not
at ordering, means refused or cancelled orders earn nothing. Needs a plan with promotions."""

import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.utils import etb
from app.models import DiscountCode, FriendInvite, FriendReferral, Order, Shop, User
from app.services.entitlements import effective_plan, require

CODE_DAYS = 60
CENT = Decimal("0.01")


class Invalid(ValueError):
    """The seller's reward settings are wrong. code: friend_reward"""

    def __init__(self, code: str = "friend_reward"):
        super().__init__(code)
        self.code = code


class NotAccepted(ValueError):
    """A friend link can't be used. reason: unknown | off | own | customer | invited.
    `shop` is the link's shop when it is still open (to show it anyway)."""

    def __init__(self, reason: str, shop: Shop | None = None):
        super().__init__(reason)
        self.reason, self.shop = reason, shop


@dataclass
class Welcome:
    shop: Shop
    inviter: User
    code: DiscountCode


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


async def set_reward(session: AsyncSession, shop: Shop, kind: str | None, value: Decimal | None) -> None:
    """Offer (or stop offering) invite-a-friend. Percent 1-50, or a fixed amount above 0. None switches it off."""
    if value is None:
        shop.friend_reward_kind = shop.friend_reward_value = None
        return
    await require(session, shop, "promotions")
    if kind not in ("percent", "fixed") or value <= 0 or (kind == "percent" and value > 50):
        raise Invalid()
    shop.friend_reward_kind, shop.friend_reward_value = kind, value.quantize(CENT)


async def enabled(session: AsyncSession, shop: Shop) -> bool:
    return shop.friend_reward_value is not None and (await effective_plan(session, shop)).promotions


def reward_label(shop: Shop) -> str:
    v = shop.friend_reward_value
    return f"{v.normalize():f}%" if shop.friend_reward_kind == "percent" else etb(v)


async def _delivered_orders(session: AsyncSession, shop_id: int, user_id: int) -> int:
    return await session.scalar(select(func.count()).select_from(Order).where(
        Order.shop_id == shop_id, Order.buyer_id == user_id, Order.status == "delivered")) or 0


async def can_invite(session: AsyncSession, shop: Shop, user: User) -> bool:
    """The shop offers it and this buyer has had an order delivered there."""
    return await enabled(session, shop) and await _delivered_orders(session, shop.id, user.id) > 0


async def invite_link(session: AsyncSession, shop: Shop, user: User, bot_username: str) -> str:
    inv = await session.scalar(select(FriendInvite).where(FriendInvite.shop_id == shop.id, FriendInvite.user_id == user.id))
    if inv is None:
        inv = FriendInvite(token=secrets.token_urlsafe(9), shop_id=shop.id, user_id=user.id)  # 12 characters
        session.add(inv)
        await session.flush()
    return f"https://t.me/{bot_username}?start=f_{inv.token}"


async def _personal_code(session: AsyncSession, shop: Shop, user_id: int) -> DiscountCode:
    while True:
        code = "FRIEND-" + secrets.token_hex(3).upper()
        if not await session.scalar(select(DiscountCode.id).where(DiscountCode.shop_id == shop.id, DiscountCode.code == code)):
            break
    dc = DiscountCode(shop_id=shop.id, code=code, kind=shop.friend_reward_kind, value=shop.friend_reward_value,
                      max_uses=1, expires_at=utcnow() + timedelta(days=CODE_DAYS), user_id=user_id)
    session.add(dc)
    await session.flush()
    return dc


async def accept(session: AsyncSession, token: str, friend: User) -> Welcome:
    """A friend opened an invite link: record who invited them and give them their code. NotAccepted otherwise."""
    inv = await session.get(FriendInvite, token) if token and len(token) <= 16 else None
    if inv is None:
        raise NotAccepted("unknown")
    shop = await session.get(Shop, inv.shop_id)
    if shop is None or shop.status != "active":
        raise NotAccepted("unknown")
    if not await enabled(session, shop):
        raise NotAccepted("off", shop)
    if inv.user_id == friend.id:
        raise NotAccepted("own", shop)
    if await session.scalar(select(Order.id).where(Order.shop_id == shop.id, Order.buyer_id == friend.id).limit(1)):
        raise NotAccepted("customer", shop)  # already ordered there: not a new customer
    if await session.scalar(select(FriendReferral.id).where(FriendReferral.shop_id == shop.id,
                                                             FriendReferral.friend_id == friend.id)):
        raise NotAccepted("invited", shop)
    code = await _personal_code(session, shop, friend.id)
    session.add(FriendReferral(shop_id=shop.id, friend_id=friend.id, inviter_id=inv.user_id, friend_code_id=code.id))
    await session.flush()
    return Welcome(shop, await session.get(User, inv.user_id), code)


async def on_delivered(session: AsyncSession, order: Order) -> None:
    """Called when an order is delivered: the friend's first delivered order in the shop earns the inviter a code.
    The notification reads FriendReferral.rewarded_order_id after commit (see notify.notify_order_delivered)."""
    ref = await session.scalar(select(FriendReferral).where(
        FriendReferral.shop_id == order.shop_id, FriendReferral.friend_id == order.buyer_id,
        FriendReferral.rewarded_order_id.is_(None)).with_for_update())
    if ref is None or await _delivered_orders(session, order.shop_id, order.buyer_id) > 1:
        return
    shop = await session.get(Shop, order.shop_id)
    if not await enabled(session, shop):
        return  # the shop stopped offering it (or its plan ended) since the friend joined
    ref.inviter_code_id = (await _personal_code(session, shop, ref.inviter_id)).id
    ref.rewarded_order_id = order.id


async def reward_for(session: AsyncSession, order: Order) -> tuple[User, DiscountCode] | None:
    """(inviter, their new code) if this order earned an invite reward."""
    ref = await session.scalar(select(FriendReferral).where(FriendReferral.rewarded_order_id == order.id))
    if ref is None or ref.inviter_code_id is None:
        return None
    return await session.get(User, ref.inviter_id), await session.get(DiscountCode, ref.inviter_code_id)


async def my_code(session: AsyncSession, shop_id: int, user_id: int) -> DiscountCode | None:
    """The buyer's unused personal code in this shop, for checkout to fill in."""
    return await session.scalar(select(DiscountCode).where(
        DiscountCode.shop_id == shop_id, DiscountCode.user_id == user_id, DiscountCode.active.is_(True),
        DiscountCode.used < func.coalesce(DiscountCode.max_uses, 1),
        (DiscountCode.expires_at.is_(None)) | (DiscountCode.expires_at > utcnow()),
    ).order_by(DiscountCode.id).limit(1))
