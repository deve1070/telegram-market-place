"""Shared message/keyboard builders used by buyer, seller and admin handlers."""

from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.core.utils import esc, etb
from app.core.config import settings
from app.i18n import t
from app.payments.base import PROVIDERS
from app.services.orders import CANCELLABLE, CONFIRMABLE, NEXT_STATUS, can_refuse


def payment_line(order, lang: str) -> str:
    if order.payment_method == "cod":
        return t("pay_cod", lang)
    info = PROVIDERS.get(order.payment_method)
    return f"💳 {info.label if info else order.payment_method} — {t('pay_state_' + order.payment_status, lang)}"


def item_name(title: str, variant_label: str) -> str:
    """"Shoes (M / Red)", or just "Shoes" for a product without options."""
    return f"{title} ({variant_label})" if variant_label else title


def order_text(order, items, lang: str) -> str:
    lines = "\n".join(
        f"• {esc(item_name(i.title, i.variant_label))} × {i.qty} — {etb(i.price * i.qty)}"
        for i in items
    )
    delivery = ""
    if order.deal_discount:
        delivery = t("deal_line", lang, percent=order.deal_percent, amount=etb(order.deal_discount)) + "\n"
    if order.discount:
        delivery += t("discount_line", lang, code=esc(order.discount_code or ""), amount=etb(order.discount)) + "\n"
    if order.delivery_zone:
        fee = etb(order.delivery_fee) if order.delivery_fee else t("free", lang)
        delivery += f"🚚 {esc(order.delivery_zone)} — {fee}\n"
    return t(
        "order_card",
        lang,
        code=order.code,
        status=t(f"status_{order.status}", lang),
        items=lines,
        delivery=delivery,
        total=etb(order.total),
        payment=payment_line(order, lang),
        address=esc(order.address_text or "—"),
        phone=order.phone,
    )


def seller_order_kb(order, lang: str):
    b = InlineKeyboardBuilder()
    nxt = NEXT_STATUS.get(order.status)
    if nxt:  # reporting a delivery has its own wording: the buyer is asked to confirm it
        label = {"shipped": "btn_handed_over", "problem": "btn_delivered_again"}.get(order.status)
        b.button(
            text=t(label, lang) if label else "➡️ " + t(f"status_{nxt}", lang),
            callback_data=f"ostat:{order.id}:{nxt}",
        )
    if order.status in CANCELLABLE and order.status != "awaiting_payment":
        b.button(text=t("cancel", lang), callback_data=f"ostat:{order.id}:cancelled")
    find = order.status in ("accepted", "packed") and order.courier_id is None  # offer it to the shop's couriers
    if find:
        b.button(text=t("btn_find_courier", lang), callback_data=f"cfind:{order.id}")
    courier = order.status in ("accepted", "packed", "shipped") and bool(settings.public_url)
    if courier:  # a link the seller forwards to whoever delivers
        b.button(text=t("btn_courier", lang), callback_data=f"cour:{order.id}")
    refuse = order.status == "shipped" and can_refuse(order)  # the courier came back with it
    if refuse:
        b.button(text=t("btn_refused", lang), callback_data=f"orefuse:{order.id}")
    if order.status == "refused":
        b.button(text=t("btn_allow_cod", lang), callback_data=f"codok:{order.id}")
    b.adjust(1)
    shown = nxt or order.status in CANCELLABLE or find or courier or refuse or order.status == "refused"
    return b.as_markup() if shown else None


def buyer_order_kb(order, lang: str):
    b = InlineKeyboardBuilder()
    if order.status in CONFIRMABLE:
        b.button(text=t("confirm_received", lang), callback_data=f"recv:{order.id}")
        if order.status == "handed_over":
            b.button(text=t("btn_not_received", lang), callback_data=f"nrecv:{order.id}")
    elif order.status == "awaiting_payment" and order.payment_status == "awaiting":
        b.button(text=t("pay_send_proof", lang), callback_data=f"payproof:{order.id}")
        b.button(text=t("btn_cancel_order", lang), callback_data=f"bcancel:{order.id}")
    elif order.status == "delivered":
        b.button(text=t("btn_rate", lang), callback_data=f"rateform:{order.id}")
    elif order.status == "awaiting_payment" and order.payment_status == "review":
        b.button(text=t("btn_dispute", lang), callback_data=f"dispute:{order.id}")
    else:
        return None
    b.adjust(1)
    return b.as_markup()
