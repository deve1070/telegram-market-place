# Search and recommendations

Goal: buyers find products by typing, in any of the bot's languages and with typos. Sellers learn what buyers
look for and cannot find. Later, buyers see related products. AI is added only where it beats simple rules, and
only after its running cost is agreed.

## User decisions (2026-12-26)

- Every active shop is searchable across the marketplace. There is no seller setting: the user said most
  shops want to be found and would not look at such a switch. Inline mode (`@bot shoes`) already behaves this
  way and stays.
- Plain text typed in the chat searches the shop the buyer is browsing (`User.current_shop_id`), with a
  "Search all shops" button. With no shop open, it searches all shops.
- Order: better search (phase 1), search in chat (phase 2), searches that found nothing in the seller's weekly
  summary (phase 3), recording buyer events (phase 4), "often bought together" (phase 5), then AI (phase 6).
- Budget for AI services: a few dollars a month. Phase 6 waits for the user's approval of the cost section.
- The advert website's own listing switch (`Shop.on_website`) is not part of this change.

## Phase 1: one search service on Postgres

Today four places match the typed text as a substring of `Product.title` (`ILIKE '%text%'`): inline mode
(`app/bot/handlers/inline.py`), the storefront and the website (`catalog.shop_products_page`) and the seller's
product list (`seller_api.list_products`). Typos, brands, descriptions, details and other scripts are missed.

New module `app/services/search.py`, used by all four (callers migrated, the `ILIKE` code removed):

- **Stored search text.** Two new columns on `products`, kept up to date by a SQLAlchemy `before_flush`
  listener so no saving path can forget them:
  - `search_head`: title, brand and category names (English and Amharic).
  - `search_body`: description (first 1,000 characters), details (`attributes`) and option values.
  Both are lowercased and have punctuation removed. Words in Ge'ez script are followed by their Latin
  transliteration, so "shama" finds ሻማ and "laptop" finds ላፕቶፕ.
- **Typo tolerance.** The Postgres extension `pg_trgm` splits words into three-letter pieces and scores two
  words by the share of pieces they have in common. A query word matches when its `word_similarity` to the
  stored text reaches 0.5 (so "samsng" finds "samsung"). Words of one or two letters use a plain substring
  match, because they have too few pieces to score. GIN trigram indexes on both columns keep this fast.
- **Words with the same meaning.** A short list of English and Amharic word groups (phone and ስልክ, shoes and
  ጫማ, ...). A query word also matches the other words of its group. Afaan Oromoo and Tigrinya groups need a
  native speaker and are left for review.
- **Price in the text.** "phone under 10000", "below 5,000", "ከ5000 በታች", "over 2000", "ከ2000 በላይ" become
  a price limit on the product's lowest variant price and are removed from the words.
- **Ranking.** Every word must match. The score is the sum of the word similarities, the title-side column
  counting double. Ties go to the newer product. If requiring every word finds nothing, any word may match.

Alternatives considered:

| Option | For | Against |
|---|---|---|
| Postgres `pg_trgm` + stored text (chosen) | No new service; typo tolerant; works on any script | Ranking is simpler than a search engine's |
| Postgres full-text search (`tsvector`) | Built in, stems English words | No Amharic stemmer; no typo tolerance |
| Meilisearch or Typesense | Very good typo handling and ranking | Another service to run and pay for; must be kept in sync with the database |
| Keep `ILIKE` | Nothing to build | The failures above |

## Phase 2: search in the chat

- A last-resort handler (registered after every other router) takes plain text in a private chat when no
  step is waiting for an answer. Commands and menu buttons are handled earlier, as now.
- It answers with one message listing up to 8 results (title, price, and the shop for marketplace results),
  one button per result that opens the full product card, and "More" for the next page. The query is kept
  in the buyer's conversation data, because Telegram button data is limited to 64 bytes.
- Inside a shop: that shop's results, then a "🔍 Search all shops" button. With no results in the shop, the
  bot says so and offers that button.
- Alternative considered: send full product cards as the shop browser does. Rejected because 5 cards per page
  push the conversation far down, and Telegram limits messages per chat per second.

## Phase 3: searches that found nothing

- Table `search_misses` (shop id or none for searches across all shops, the normalized query, a day, a count).
  No buyer is recorded. Rows older than 60 days are deleted when the weekly summaries run.
- Recorded for searches in the chat, the Mini App storefront and the website, on the first page only. Inline
  mode is not recorded, because it searches on every keystroke and would count half-typed words.
- The seller's weekly summary gains two sections: the shop's own searches that found nothing (top 5), and
  searches across all shops that found nothing at least 3 times that week (top 3).
- Alternative considered: storing every search. Rejected: more data than this needs, and it would record
  what each buyer looked for.

## Phase 4: recording buyer events

Table `product_events` (buyer, product, kind: view | cart, time). Orders are not repeated there; they are
already in `orders` and `order_items`. This is the history any later recommender learns from. It cannot be
collected after the fact, so it starts before it is used.

After 180 days an event loses its buyer: `user_id` is cleared and `visit` gets a random number shared by that
buyer's events of the same day. The user chose this (2026-12-26) over deleting old events, to keep the patterns
("viewed together", "carted after viewing") for training without a personal history across days.

Alternatives considered: delete after 180 days (no long-term data); keep everything with the buyer for a year
or longer (a longer personal history per buyer than recommendations need).

## Phase 5: "often bought together"

For a product P, count the other products that appear in the same orders as P over the last 180 days. The
top 3 with at least 2 shared orders are shown under the product card. SQL only, no model. It works with little
data, which a learned recommender does not.

## Phase 6: AI (waiting for the cost approval)

Trial (2026-12-26): 20 products and 20 searches in Amharic and English, scored by whether the first result is
the right kind of product. Small self-hosted models: `paraphrase-multilingual-MiniLM-L12-v2` 17 of 20 (about
650 MB of memory), `potion-multilingual-128M` 18 of 20 (about 1.3 GB). The misses were short Amharic words.
The user asked to try free options first; Cloudflare Workers AI `bge-m3` (free within 10,000 "neurons" a day)
is tested on the live server with the admin command `/aitest` (app/services/ai_trial.py).

Two uses, both cheap at this size:

1. **Tidying imported posts.** When a channel post becomes a product, Claude Haiku 5.5 reads the caption and
   returns the brand, category, condition, details and an English title for an Amharic one. The seller sees
   them as suggestions in the product, not as silent changes.
2. **Search by meaning and "similar items".** A multilingual embedding model turns each product's text into a
   vector (a list of numbers) such that texts with the same meaning, in any language, get nearby vectors. The
   vectors are stored in Postgres with the `pgvector` extension. A query is turned into a vector the same way
   and the nearest products are returned. "Similar items" is the same lookup starting from a product.
   Anthropic does not make embedding models and recommends Voyage AI.

### Cost estimate

Prices checked on 2026-12-26:
- Claude Haiku 5.5: $0.10 per million input tokens and $0.50 per million output tokens; the Batch API halves
  both.
- Voyage AI: `voyage-4-lite` costs $0.02 per million tokens with the first 200 million tokens free per account.
  That figure comes from Voyage's pricing page as quoted in search results; confirm it when signing up.

A token is roughly 4 English characters; Amharic text uses more tokens per word.

| Work | Tokens per item | Cost per item | 1,000 a month | 10,000 a month |
|---|---|---|---|---|
| Tidy one post (Haiku): ~900 in, ~300 out | 1,200 | $0.00024 | $0.24 | $2.40 |
| Same through the Batch API (answers within hours) | 1,200 | $0.00012 | $0.12 | $1.20 |
| Embed one product (Voyage) | ~250 | $0.000005 | $0.005 | $0.05 |
| Embed one search (Voyage) | ~10 | $0.0000002 | (10,000 searches: $0.002) | (100,000 searches: $0.02) |

- Embeddings stay inside Voyage's free 200 million tokens for a long time. That is about 800,000 product
  texts.
- Tidying posts is the only real cost: about $2.40 a month at 10,000 new products a month.
- Storage: 10,000 vectors of 1,024 numbers take about 40 MB in Postgres.
- Railway's standard Postgres may not include `pgvector`. Railway offers a Postgres template with it, but
  moving the database to it is a one-time migration that needs care.
- Running an embedding model on the Railway server instead (for example `multilingual-e5-small`) costs
  nothing per call, but holds about 500 MB more memory. At Railway's memory price that is around $5 a month,
  more than the API at this size.

Alternatives considered for phase 6:

| Option | For | Against |
|---|---|---|
| Haiku for tidying + Voyage embeddings (proposed) | Cents a month; no model to host | Two outside services; product text is sent to them |
| Self-hosted embedding model | No per-call cost; text stays on the server | About $5 a month of memory; slower on a small server |
| A learned recommender (collaborative filtering) | Personal suggestions | Needs thousands of buyers' history; worse than rules on little data |

## Tests

- Search service: typos, Ge'ez and Latin, same-meaning words, price limits, every-word then any-word, ranking,
  hidden products and inactive shops excluded.
- The four migrated callers keep their behavior (existing inline, storefront, site and seller tests) and gain
  typo tolerance.
- Chat search: inside a shop, all shops, no results, paging, opening a result; text during checkout is not
  taken as a search.

## Phase 6 design: search by meaning and similar items (Cloudflare `bge-m3`)

`/aitest` on the live server (2026-12-26): `bge-m3` put the right kind of product first in 20 of 20 searches,
0.6 s for 40 texts, vectors of 1,024 numbers. User decisions: every search runs both methods and merges them;
"Similar items" shows the same shop first, with a button for other shops.

- **Vectors.** `products.embedding` (1,024 float32 numbers scaled to length 1, stored as 4,096 raw bytes) and
  `embedded_at`. Editing a
  searched field clears both (the same `before_flush` listener that fills the search text). A background task
  embeds up to 96 products a minute that have no vector, in batches of 32 texts per Cloudflare call. The text
  is title, brand, category, details and the first 500 characters of the description, in the seller's words.
- **Index in memory.** All vectors as one `numpy` matrix (10,000 products take 40 MB). Before each search, rows
  with `embedded_at` newer than the last load are added or replaced, so the index is never more than one
  search behind the database. Nearest products by dot product, which equals the cosine for length-1 vectors.
  The bot, the Mini App and the website run in one process, so one index serves all of them.
- **Merging.** Up to 60 candidates from each method. Meaning candidates below a minimum similarity (MIN_SIM) are
  dropped, so a meaningless query does not return random products. The rest go through the same filters as
  the typo search (shop, category, price, visibility). Each product scores Σ 1 / (60 + rank) over the lists
  it appears in (reciprocal rank fusion, which needs no tuning between two very different score scales).
- **Query vectors** are cached in memory (the last 500), because paging asks for the same query again.
- **When Cloudflare is unavailable** (no credentials, an error, more than 3 seconds, the daily allowance used up)
  the typo search alone answers and the failure is logged. Search keeps working; it only loses the meaning part.
- **Similar items.** On a product card: up to 3 products of the same shop nearest to it (in stock, not already
  shown as bought together), then "More like this in other shops" when such products exist, which lists up
  to 8 from other shops.
- **Calibration.** `/aitest` also reports the lowest similarity of a correct first result and the highest
  similarity of unrelated searches, to set MIN_SIM between them. First run (2026-12-26): 0.55 and 0.50, so
  MIN_SIM = 0.52. The gap is small and the sample is 25 searches; recheck when real searches show misses.

Alternatives considered:

| Option | For | Against |
|---|---|---|
| Raw bytes column + `numpy` index in memory (chosen) | Works on Railway's standard Postgres; fast at this size; loads without conversion | Index rebuilt at each start; one process only |
| `real[]` column + `numpy` index | Readable in SQL | 10,000 products load as 10 million Python numbers (about 240 MB for a moment) |
| `pgvector` | Search inside Postgres; scales to millions | Railway's standard Postgres image likely lacks it; moving the database is risky |
| Similarity computed in SQL over `real[]` | No new dependency | About 1 million multiplications per search per 1,000 products; slow as shops grow |
