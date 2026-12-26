"""Product search: typo-tolerant, across scripts, with price limits in the text (docs/dev_plans/search_and_recommendations.md).

Each query word, or a word with the same meaning (searchtext.alternatives), must be found in a product's stored
search text (Product.search_head / search_body). "Found" uses Postgres pg_trgm: `word <% text` is true when the
word's trigram word_similarity to some part of the text reaches pg_trgm.word_similarity_threshold, set to
THRESHOLD for each search, so "samsng" (0.57 to "samsung") finds "samsung". Words of up to SHORT_WORD letters
must reach SHORT_THRESHOLD instead: they share a larger part of their trigrams with unrelated words ("shama",
candle, and "chama", shoe, score 0.5). Words of one or two letters have too few trigrams and must start a word.
If no product has every word, products with any of them are returned. Results are ranked by summed similarity,
the head (title, brand, category) counting double."""

import re
from dataclasses import dataclass

from sqlalchemy import Select, and_, false, func, literal, or_, select, text as sql
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import searchtext
from app.models import Product, ProductVariant, Shop

THRESHOLD = 0.5  # pg_trgm's default, 0.6, misses one-letter typos in 7-letter words
SHORT_WORD, SHORT_THRESHOLD = 5, 0.6
SHORT = 3  # words shorter than this are matched at a word start instead of by trigrams


@dataclass
class Page:
    items: list[tuple[Product, Shop]]
    more: bool


def _word_match(alt: str):
    if len(alt) < SHORT:
        pattern = r"\m" + re.escape(alt)
        return or_(Product.search_head.op("~")(pattern), Product.search_body.op("~")(pattern))
    def near(col):
        found = literal(alt).op("<%")(col)  # uses the trigram index
        if len(alt) <= SHORT_WORD:
            found = and_(found, func.word_similarity(alt, col) >= SHORT_THRESHOLD)
        return found

    return or_(near(Product.search_head), near(Product.search_body))


def _word_score(alts: list[str]):
    return func.greatest(*[
        2 * func.word_similarity(alt, Product.search_head) + func.word_similarity(alt, Product.search_body)
        for alt in alts
    ])


def _lowest_price():
    return (
        select(func.min(ProductVariant.price))
        .where(ProductVariant.product_id == Product.id, ProductVariant.active.is_(True))
        .correlate(Product)
        .scalar_subquery()
    )


def _base(public: bool, shop_id: int | None, category_id: int | None, q: searchtext.Query) -> Select:
    stmt = select(Product, Shop).join(Shop, Shop.id == Product.shop_id)
    if public:
        stmt = stmt.where(Product.status == "active", Shop.status == "active")
    if shop_id is not None:
        stmt = stmt.where(Product.shop_id == shop_id)
    if category_id:
        stmt = stmt.where(Product.category_id == category_id)
    if q.max_price is not None:
        stmt = stmt.where(_lowest_price() <= q.max_price)
    if q.min_price is not None:
        stmt = stmt.where(_lowest_price() >= q.min_price)
    return stmt


async def find(
    session: AsyncSession,
    text: str,
    *,
    shop_id: int | None = None,
    category_id: int | None = None,
    public: bool = True,
    page: int = 0,
    size: int = 8,
) -> Page:
    """One page of products matching `text`, best first; newest first when the text has no words.
    `shop_id` limits to one shop (None = every shop). `public` = only active products of active shops (buyers);
    False also returns hidden products, for the seller's own list."""
    q = searchtext.parse(text)
    stmt = _base(public, shop_id, category_id, q)
    if not q.words:
        stmt = stmt.order_by(Product.id.desc())
    else:
        # SET LOCAL lasts until the end of the current transaction, so it never leaks to other queries
        await session.execute(sql(f"SET LOCAL pg_trgm.word_similarity_threshold = {THRESHOLD}"))
        alts = [searchtext.alternatives(w) for w in q.words]
        per_word = [or_(*[_word_match(a) for a in group]) for group in alts]
        every = stmt.where(and_(*per_word))
        has_every = await session.scalar(select(every.with_only_columns(Product.id).limit(1).exists()))
        stmt = every if has_every else stmt.where(or_(*per_word) if per_word else false())
        score = sum((_word_score(group) for group in alts), start=literal(0.0))
        stmt = stmt.order_by(score.desc(), Product.id.desc())
    rows = (await session.execute(stmt.limit(size + 1).offset(page * size))).all()
    return Page([(p, s) for p, s in rows[:size]], len(rows) > size)
