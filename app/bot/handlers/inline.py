"""Inline sharing: "@<bot> shoes" in any chat lists matching products; choosing one sends a product card with a Buy
button (the same card as a channel post). Shop members search their own shop; everyone else, all active shops.
Inline mode must be switched on once in @BotFather (/setinline)."""

from aiogram import Bot, Router
from aiogram.types import (
    InlineQuery,
    InlineQueryResultArticle,
    InlineQueryResultCachedPhoto,
    InputTextMessageContent,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Product, Shop, User
from app.services import channels, members, social_proof

router = Router()
RESULTS = 20


async def search(session: AsyncSession, user: User, text: str) -> list[tuple[Product, Shop]]:
    q = (select(Product, Shop).join(Shop, Shop.id == Product.shop_id)
         .where(Product.status == "active", Shop.status == "active"))
    m = await members.active_membership(session, user.id)
    if m:
        q = q.where(Shop.id == m.shop.id)
    words = text.strip()[:60]
    if words:
        q = q.where(Product.title.ilike("%" + words.replace("%", r"\%").replace("_", r"\_") + "%", escape="\\"))
    return [(p, s) for p, s in (await session.execute(q.order_by(Product.id.desc()).limit(RESULTS))).all()]


@router.inline_query()
async def on_inline(query: InlineQuery, session: AsyncSession, user: User, lang: str, bot: Bot):
    username = (await bot.me()).username
    results = []
    found = await search(session, user, query.query)
    sold = await social_proof.sold_counts(session, [p.id for p, _s in found])
    for p, shop in found:
        text, buttons = channels.render(p, shop, lang, username, sold.get(p.id, 0))
        markup = channels.markup(buttons)
        if p.photos:
            results.append(InlineQueryResultCachedPhoto(
                id=f"p{p.id}", photo_file_id=p.photos[0].file_id, caption=text, reply_markup=markup,
                title=p.title, description=shop.name))
        else:
            results.append(InlineQueryResultArticle(
                id=f"p{p.id}", title=p.title, description=shop.name, reply_markup=markup,
                input_message_content=InputTextMessageContent(message_text=text)))
    # personal: a shop member's results differ from everyone else's
    await query.answer(results, cache_time=30, is_personal=True)
