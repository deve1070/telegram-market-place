"""Trial of search by meaning on Cloudflare Workers AI (docs/dev_plans/search_and_recommendations.md, phase 6).

The same 20 products and 20 searches used to test the small self-hosted models: each search should rank a product
of the right kind (phone, shoe, dress, ...) first, often across languages ("ቡና" -> roasted coffee). UNRELATED
searches match none of the products; their best similarity against the lowest similarity of a correct first
result shows where semantic.MIN_SIM belongs. The admin runs it with /aitest on the live server."""

import time
from dataclasses import dataclass

from app.services import embeddings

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
UNRELATED = ["car engine oil", "ትራክተር", "football tickets", "xqzv", "ሆቴል ክፍል"]


@dataclass
class Result:
    right: int
    misses: list[str]
    seconds: float
    dim: int
    lowest_right: float  # similarity of the weakest correct first result
    highest_unrelated: float  # best similarity any unrelated search reached


async def run() -> Result:
    started = time.monotonic()
    texts = [t for t, _k in PRODUCTS] + [t for t, _k in SEARCHES] + UNRELATED
    vecs = await embeddings.embed(texts)
    products, searches, unrelated = vecs[:len(PRODUCTS)], vecs[len(PRODUCTS):len(PRODUCTS) + len(SEARCHES)], \
        vecs[len(PRODUCTS) + len(SEARCHES):]
    right, misses, right_sims = 0, [], []
    for (query, kind), vec in zip(SEARCHES, searches):
        sims = products @ vec
        best = int(sims.argmax())
        if PRODUCTS[best][1] == kind:
            right += 1
            right_sims.append(float(sims[best]))
        else:
            misses.append(f"{query} -> {PRODUCTS[best][0]}")
    return Result(right, misses, time.monotonic() - started, int(vecs.shape[1]),
                  min(right_sims, default=0.0), float((unrelated @ products.T).max()))
