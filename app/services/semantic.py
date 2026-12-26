"""Search by meaning (docs/dev_plans/search_and_recommendations.md, phase 6).

Every embedded product's vector sits in one numpy matrix in memory (the bot, the Mini App and the website share
this process). refresh() adds or replaces the rows embedded since the last call, so callers run it before
reading. nearest() ranks products by dot product with a query vector; vectors have length 1, so that is the
cosine similarity. Visibility, shop, category and price are checked against the database by the caller,
because the index does not follow those changes."""

from datetime import datetime, timezone

import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Category, Product, Shop
from app.services import embeddings

# below this a product is not considered related to the query. /aitest on 2026-12-26: weakest correct first result
# 0.55, best unrelated search 0.50
MIN_SIM = 0.52
PENDING_PER_RUN = 96  # products embedded per background run (one run a minute)


class _Index:
    def __init__(self) -> None:
        self.ids = np.zeros(0, dtype=np.int64)
        self.shops = np.zeros(0, dtype=np.int64)
        self.vecs = np.zeros((0, embeddings.DIM), dtype=np.float32)
        self.row: dict[int, int] = {}
        self.seen: datetime | None = None  # newest embedded_at loaded

    def upsert(self, rows: list[tuple[int, int, bytes, datetime]]) -> None:
        new_ids, new_shops, new_vecs = [], [], []
        for pid, shop_id, raw, at in rows:
            vec = np.frombuffer(raw, dtype=np.float32)
            if pid in self.row:
                i = self.row[pid]
                self.vecs[i], self.shops[i] = vec, shop_id
            else:
                new_ids.append(pid)
                new_shops.append(shop_id)
                new_vecs.append(vec)
            self.seen = at if self.seen is None or at > self.seen else self.seen
        if new_ids:
            if not len(self.ids):  # the first rows set the vector size (1,024 for bge-m3)
                self.vecs = np.zeros((0, len(new_vecs[0])), dtype=np.float32)
            start = len(self.ids)
            self.ids = np.concatenate([self.ids, np.asarray(new_ids, dtype=np.int64)])
            self.shops = np.concatenate([self.shops, np.asarray(new_shops, dtype=np.int64)])
            self.vecs = np.vstack([self.vecs, np.asarray(new_vecs, dtype=np.float32)])
            self.row.update({pid: start + k for k, pid in enumerate(new_ids)})


_index = _Index()


def reset() -> None:
    """Forget the index (tests start each run from an empty database)."""
    global _index
    _index = _Index()


async def refresh(session: AsyncSession) -> None:
    stmt = select(Product.id, Product.shop_id, Product.embedding, Product.embedded_at).where(
        Product.embedding.isnot(None), Product.embedded_at.isnot(None))
    if _index.seen is not None:
        stmt = stmt.where(Product.embedded_at > _index.seen)
    rows = (await session.execute(stmt)).all()
    if rows:
        _index.upsert([tuple(r) for r in rows])


def vector_of(product_id: int) -> np.ndarray | None:
    i = _index.row.get(product_id)
    return None if i is None else _index.vecs[i]


def nearest(vec: np.ndarray, limit: int, *, shop_id: int | None = None, other_shops_than: int | None = None,
            exclude: set[int] = frozenset()) -> list[tuple[int, float]]:
    """(product id, similarity) of the closest products at or above MIN_SIM, closest first."""
    if not len(_index.ids):
        return []
    sims = _index.vecs @ vec
    keep = sims >= MIN_SIM
    if shop_id is not None:
        keep &= _index.shops == shop_id
    if other_shops_than is not None:
        keep &= _index.shops != other_shops_than
    idx = np.flatnonzero(keep)
    idx = idx[np.argsort(-sims[idx])]
    out = []
    for i in idx:
        pid = int(_index.ids[i])
        if pid not in exclude:
            out.append((pid, float(sims[i])))
            if len(out) == limit:
                break
    return out


def product_text(p: Product, category: Category | None) -> str:
    """What is embedded: the seller's own words, without the transliterations of the search text."""
    parts = [p.title, p.brand, category.name_en if category else "", category.name_am if category else "",
             " ".join(f"{k} {v}" for k, v in (p.attributes or {}).items()), (p.description or "")[:500]]
    return ". ".join(x for x in parts if x)


async def embed_pending(session: AsyncSession) -> int:
    """Embed visible products of active shops that have no vector yet; returns how many."""
    if not embeddings.configured():
        return 0
    rows = (await session.execute(
        select(Product, Category).outerjoin(Category, Category.id == Product.category_id)
        .join(Shop, Shop.id == Product.shop_id)
        .where(Product.embedding.is_(None), Product.status == "active", Shop.status == "active")
        .order_by(Product.id).limit(PENDING_PER_RUN)
    )).all()
    if not rows:
        return 0
    try:
        vecs = await embeddings.embed([product_text(p, c) for p, c in rows])
    except Exception as e:  # the products stay without a vector and are tried again next run
        embeddings.warn_unavailable(e)
        return 0
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    for (p, _c), vec in zip(rows, vecs):
        p.embedding, p.embedded_at = vec.astype(np.float32).tobytes(), now
    return len(rows)
