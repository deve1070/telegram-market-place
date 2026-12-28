import logging
from urllib.parse import quote

from aiogram import Bot
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.views import buyer_order_kb, order_text, seller_order_kb
from app.i18n import t
from app.core.utils import esc
from app.models import Order, Shop, User
from app.services import friends, members, orders

log = logging.getLogger(__name__)


async def notify_new_order(bot: Bot, session: AsyncSession, order: Order) -> None:
    """Tell every shop member about an order that is ready for action (COD placed, or payment verified)."""
    key = "new_order_seller" if order.payment_method == "cod" else "new_paid_order"
    items = await orders.get_items(session, order.id)

    async def send(chat_id: int, lang: str):
        await bot.send_message(chat_id, f"{t(key, lang)}\n{order_text(order, items, lang)}",
                               reply_markup=seller_order_kb(order, lang))
        if order.lat is not None:
            await bot.send_location(chat_id, order.lat, order.lng)

    await members.notify(bot, session, order.shop_id, send)


async def notify_order_delivered(bot: Bot, session: AsyncSession, order: Order) -> None:
    """An order was delivered (the buyer confirmed it in the chat or the app, or the courier did). Tells every shop
    member; gives an inviter the code this order earned; offers a first-time buyer their own invite link."""

    async def send(chat_id: int, lang: str):
        await bot.send_message(chat_id, t("order_update", lang, code=order.code, status=t("status_delivered", lang)))

    await members.notify(bot, session, order.shop_id, send)
    shop = await session.get(Shop, order.shop_id)
    reward = await friends.reward_for(session, order)
    if reward:
        inviter, code = reward
        try:
            await bot.send_message(inviter.telegram_id, t("friend_rewarded", inviter.language or "en", shop=esc(shop.name),
                                                          reward=friends.reward_label(shop), code=code.code,
                                                          days=friends.CODE_DAYS))
        except Exception:
            log.warning("could not tell inviter %s about their reward", inviter.telegram_id, exc_info=True)
    buyer = await session.get(User, order.buyer_id)
    first = await session.scalar(select(func.count()).select_from(Order).where(
        Order.shop_id == shop.id, Order.buyer_id == buyer.id, Order.status == "delivered")) == 1
    if first and await friends.can_invite(session, shop, buyer):
        lang = buyer.language or "en"
        text, kb = await invite_offer(session, bot, shop, buyer, lang)
        await session.commit()  # the invite link's token
        try:
            await bot.send_message(buyer.telegram_id, text, reply_markup=kb)
        except Exception:
            log.warning("could not offer an invite link to %s", buyer.telegram_id, exc_info=True)


async def invite_offer(session: AsyncSession, bot: Bot, shop: Shop, buyer: User, lang: str):
    """(text, keyboard with a Share button) inviting the buyer to share their link for this shop."""
    link = await friends.invite_link(session, shop, buyer, (await bot.me()).username)
    reward = friends.reward_label(shop)
    share = t("friend_share_text", lang, shop=shop.name, reward=reward)
    b = InlineKeyboardBuilder()
    b.button(text=t("btn_friend_share", lang), url=f"https://t.me/share/url?url={quote(link)}&text={quote(share)}")
    return t("friend_offer", lang, shop=esc(shop.name), reward=reward), b.as_markup()


async def notify_buyer_status(bot: Bot, session: AsyncSession, order: Order) -> None:
    """Tell the buyer their order moved to its current status (shared by the chat and the seller dashboard)."""
    buyer = await session.get(User, order.buyer_id)
    lang = buyer.language or "en"
    if order.status == "handed_over":  # reported delivered: the buyer is asked to confirm (buyer_order_kb)
        text = t("handed_ask", lang, code=order.code)
    else:
        text = t("order_update", lang, code=order.code, status=t(f"status_{order.status}", lang))
    if order.status == "refused":
        text += "\n\n" + t("refused_buyer_note", lang)
    try:
        await bot.send_message(buyer.telegram_id, text, reply_markup=buyer_order_kb(order, lang))
    except Exception:
        log.warning("could not notify buyer %s about order %s", buyer.telegram_id, order.code, exc_info=True)


async def notify_buyer_payment_decision(bot: Bot, session: AsyncSession, order: Order, received: bool) -> None:
    """After the seller confirms/denies a payment: tell the buyer; a confirmed order also goes to the seller as 'paid'."""
    buyer = await session.get(User, order.buyer_id)
    lang = buyer.language or "en"
    try:
        if received:
            await bot.send_message(buyer.telegram_id, t("seller_confirmed_buyer", lang, code=order.code))
        else:
            b = InlineKeyboardBuilder()
            b.button(text=t("pay_send_proof", lang), callback_data=f"payproof:{order.id}")
            b.button(text=t("btn_dispute", lang), callback_data=f"dispute:{order.id}")
            b.adjust(1)
            await bot.send_message(buyer.telegram_id, t("seller_denied_buyer", lang, code=order.code), reply_markup=b.as_markup())
    except Exception:
        log.warning("could not notify buyer %s about the payment decision", buyer.telegram_id, exc_info=True)
    if received:
        await notify_new_order(bot, session, order)