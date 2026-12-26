"""Trial of search by meaning on Cloudflare Workers AI (docs/dev_plans/search_and_recommendations.md, phase 6).

The same 20 products and 20 searches used to test the small self-hosted models: each search should rank a product
of the right kind (phone, shoe, dress, ...) first, often across languages ("ቡና" -> roasted coffee). The admin runs
it with /aitest on the live server, where the Cloudflare credentials are."""

import math
import time

import aiohttp

from app.core.config import settings

MODEL = "@cf/baai/bge-m3"

PRODUCTS = [  # (text, kind)
    ("Samsung Galaxy A14 smartphone 128GB", "phone"), ("iPhone 12 Pro used good condition", "phone"),
    ("ቴክኖ ስፓርክ 10 ስልክ አዲስ", "phone"), ("Men's leather shoes brown", "shoe"), ("የሴቶች ጫማ ተረከዝ ያለው", "shoe"),
    ("Nike running sneakers", "shoe"), ("Habesha kemis traditional dress white", "dress"),
    ("የሀበሻ ቀሚስ በጥልፍ", "dress"), ("Women's handbag black leather", "bag"), ("ቦርሳ ለትምህርት ቤት", "bag"),
    ("HP laptop core i5 8GB RAM", "laptop"), ("ላፕቶፕ ዴል አዲስ", "laptop"),
    ("Ethiopian Yirgacheffe coffee beans 1kg", "coffee"), ("የጅማ ቡና የተቆላ", "coffee"),
    ("Pure white honey from Tigray", "honey"), ("ንጹህ ማር 1 ኪሎ", "honey"), ("Wall clock wooden", "clock"),
    ("የእጅ ሰዓት ለወንዶች", "clock"), ("Perfume for women 100ml", "perfume"), ("ሽቶ የወንዶች", "perfume"),
]
SEARCHES = [  # (text, kind of product that should come first)
    ("ስልክ", "phone"), ("smartphone", "phone"), ("phone samsung", "phone"), ("ጫማ ወንድ", "shoe"),
    ("high heels", "shoe"), ("sneakers", "shoe"), ("traditional dress", "dress"), ("ቀሚስ", "dress"),
    ("school bag", "bag"), ("ቦርሳ", "bag"), ("ኮምፒውተር", "laptop"), ("dell laptop", "laptop"), ("ቡና", "coffee"),
    ("roasted coffee", "coffee"), ("ማር", "honey"), ("honey", "honey"), ("wristwatch men", "clock"),
    ("ሽቶ ሴቶች", "perfume"), ("men's perfume", "perfume"), ("ሰዓት", "clock"),
]


class TrialError(Exception):
    pass


def configured() -> bool:
    return bool(settings.cf_account_id and settings.cf_ai_token)


async def embed(texts: list[str]) -> list[list[float]]:
    url = f"https://api.cloudflare.com/client/v4/accounts/{settings.cf_account_id}/ai/run/{MODEL}"
    headers = {"Authorization": f"Bearer {settings.cf_ai_token}"}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=60)) as http:
        async with http.post(url, json={"text": texts}, headers=headers) as res:
            body = await res.json(content_type=None)
    if not body.get("success"):
        raise TrialError(f"Cloudflare answered {res.status}: {str(body.get('errors'))[:300]}")
    data = (body.get("result") or {}).get("data")
    if not isinstance(data, list) or len(data) != len(texts):
        raise TrialError(f"unexpected answer: {str(body)[:300]}")
    return data


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)) or 1.0)


async def run() -> tuple[int, list[str], float, int]:
    """(searches whose first result is the right kind, the misses as "search -> first result", seconds, dimension)"""
    started = time.monotonic()
    products = await embed([text for text, _kind in PRODUCTS])
    searches = await embed([text for text, _kind in SEARCHES])
    right, misses = 0, []
    for (query, kind), vec in zip(SEARCHES, searches):
        best = max(range(len(PRODUCTS)), key=lambda i: _cosine(vec, products[i]))
        if PRODUCTS[best][1] == kind:
            right += 1
        else:
            misses.append(f"{query} -> {PRODUCTS[best][0]}")
    return right, misses, time.monotonic() - started, len(products[0])
