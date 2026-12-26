"""Text to vectors with Cloudflare Workers AI `bge-m3` (docs/dev_plans/search_and_recommendations.md, phase 6).

A vector is 1,024 numbers; texts with the same meaning, in any of the bot's languages, get nearby vectors. Every
vector returned here is scaled to length 1, so the dot product of two vectors is their cosine similarity."""

import logging
import time
from collections import OrderedDict

import aiohttp
import numpy as np

from app.core.config import settings

log = logging.getLogger(__name__)
MODEL = "@cf/baai/bge-m3"
DIM = 1024
BATCH = 32  # texts per call
QUERY_TIMEOUT = 3  # seconds a search waits for its query vector before answering without it
_CACHE_SIZE = 500
_query_cache: OrderedDict[str, np.ndarray] = OrderedDict()
_last_warning = 0.0


class EmbeddingError(Exception):
    pass


def configured() -> bool:
    return bool(settings.cf_account_id and settings.cf_ai_token)


def _unit(rows) -> np.ndarray:
    m = np.asarray(rows, dtype=np.float32)
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    return m / np.where(norms == 0, 1, norms)


async def embed(texts: list[str], timeout: float = 60) -> np.ndarray:
    """One row per text, each of length 1. Raises EmbeddingError when Cloudflare refuses or answers oddly."""
    url = f"https://api.cloudflare.com/client/v4/accounts/{settings.cf_account_id}/ai/run/{MODEL}"
    headers = {"Authorization": f"Bearer {settings.cf_ai_token}"}
    rows: list = []
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as http:
        for start in range(0, len(texts), BATCH):
            chunk = texts[start:start + BATCH]
            async with http.post(url, json={"text": chunk}, headers=headers) as res:
                body = await res.json(content_type=None)
            if not body.get("success"):
                raise EmbeddingError(f"Cloudflare answered {res.status}: {str(body.get('errors'))[:300]}")
            data = (body.get("result") or {}).get("data")
            if not isinstance(data, list) or len(data) != len(chunk):
                raise EmbeddingError(f"unexpected answer: {str(body)[:300]}")
            rows += data
    return _unit(rows)


def warn_unavailable(e: Exception) -> None:
    """Log that Cloudflare could not be used, at most once per 5 minutes (an outage or a used-up daily allowance
    would otherwise log on every search and every background run)."""
    global _last_warning
    if time.monotonic() - _last_warning > 300:
        _last_warning = time.monotonic()
        log.warning("search by meaning unavailable: %r", e)


def reset() -> None:
    """Forget cached query vectors (tests replace Cloudflare by fake vectors)."""
    _query_cache.clear()


async def query_vector(text: str) -> np.ndarray | None:
    """The vector of a buyer's search, or None when it can't be had quickly (the search then uses words only)."""
    if not configured():
        return None
    key = text.strip().lower()
    if key in _query_cache:
        _query_cache.move_to_end(key)
        return _query_cache[key]
    try:
        vec = (await embed([key], timeout=QUERY_TIMEOUT))[0]
    except Exception as e:  # network, timeout, refusal: search by words alone
        warn_unavailable(e)
        return None
    _query_cache[key] = vec
    if len(_query_cache) > _CACHE_SIZE:
        _query_cache.popitem(last=False)
    return vec
