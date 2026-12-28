# Shop ratings: only real buyers count

## Goal

A shop's star rating must come only from people who bought from it and received the order. The seller and their staff must not be able to rate their own shop, and one buyer must not be able to move the average alone.

## What already holds

- A review belongs to one order (`reviews.order_id` is unique), and only that order's buyer can send it, from the bot chat (`rate:` in `app/bot/handlers/reviews.py`) or the Mini App (`order_review` in `app/webapp/api.py`).
- The order must be `delivered`. Since migration 0028 that means the buyer confirmed it, 3 days passed after the shop reported it with no answer, or an admin confirmed it.
- A person with no order has no rating button, and the Mini App endpoint refuses them.

## Gaps

1. **Own shop.** A shop member (the owner or staff, rows of `shop_members`) can order from their own shop, mark it delivered, confirm it as the buyer and rate it.
2. **Repeat orders.** `refresh_shop_stats` averages every visible review, so one buyer with ten delivered orders counts ten times.
3. **Second Telegram account.** A seller can buy from their shop with another account. This cannot be stopped completely. It can be caught when the order uses a phone number the shop is known by.

## Decisions (user answers)

| Question | Answer |
|---|---|
| Own shop | Block the rating, not the order. Sellers can still place test orders. |
| Repeat buyers | One vote per buyer: their latest visible rating of the shop counts. |
| Extra checks | Refuse the rating when the order's phone matches a phone the shop is known by. No minimum amount, no report button for now. |

## Design

### One rule, one place

New `reviews.can_review(session, order) -> str | None` in `app/services/reviews.py` returns `None` when the order may be rated, or the reason it may not:

| Reason | Condition |
|---|---|
| `not_delivered` | `order.status != "delivered"` |
| `already` | a review for this order exists |
| `own_shop` | the buyer is a member of `order.shop_id` (`members.is_member`) |
| `shop_phone` | `norm_phone(order.phone)` equals the normalized phone of the shop (`shops.phone`), of any member (`users.phone`), or of any of the shop's wallet payment accounts (`shop_payment_accounts` of type telebirr) |

Every caller uses it, and nothing else decides:

- `add_review` returns `None` when `can_review` gives a reason.
- `delivery.after_confirmed` sends the rating prompt only when `can_review` is `None`.
- `cb_rateform` and `cb_rate` answer with the reason's text (`review_own_shop`) instead of the current silent answer.
- `order_json` in the Mini App sets `can_review` from it.

Phones are compared after `app/core/utils.norm_phone`, so `0911…` and `+251911…` match.

### One vote per buyer

Every review stays stored and visible to its author. Only the shop's numbers change:

- `refresh_shop_stats` averages, for each buyer, only their newest visible review of the shop. In SQL: `SELECT DISTINCT ON (buyer_id) rating FROM reviews WHERE shop_id = :s AND status = 'visible' ORDER BY buyer_id, id DESC`, then `avg` and `count` over those rows. `shops.rating_count` becomes the number of buyers who rated.
- `list_reviews` (the shop's review list in the bot and the Mini App) shows the same rows: the newest review of each buyer, newest first. Older reviews by the same buyer are not shown, so the list matches the count.

No new column is needed.

### Staff who join later

When `members.py` adds a staff member, that person's reviews of the shop get `status = "hidden"` and `refresh_shop_stats` runs. They stay hidden if the person later leaves.

### Existing data

Migration 0029 (data only):

1. Hide reviews whose buyer is a current member of the reviewed shop.
2. Hide reviews whose order phone matches the shop's phones as defined above. This runs in Python inside the migration, because `norm_phone` is Python.
3. Recompute `rating_avg` and `rating_count` for every shop with the per-buyer rule.

### Texts (4 languages)

- `review_own_shop`: "You can't rate this shop: it is your own, or the order used the shop's phone number."

One text covers both reasons, so a seller is not told which check caught them.

## Alternatives considered

| Option | For | Against |
|---|---|---|
| Block members from ordering at all | Simplest rule | Sellers lose the way to test their own checkout and payment |
| Every order counts (today) | No change | One buyer, honest or not, can move the average alone |
| Store a `counts` flag on each review instead of computing per buyer | Faster reads | A second source of truth that must be kept in step on every new review, hide and unhide; the shop count is already cached in `shops.rating_*` |
| Minimum order amount for a rating | Fake orders cost money | Silences honest buyers of cheap items. Not chosen |
| Seller "Report review" button plus admin queue | Also handles fake bad reviews from competitors | More work; there is no admin review screen yet. Kept for later |
| Weight ratings by buyer account age or number of shops bought from | Harder to fake | Hard to explain to sellers; new honest buyers count less |

## Tests

New `tests/test_shop_ratings.py`:

- An owner and a staff member get no prompt, `rate:` is refused, and the Mini App answers 409.
- An order whose phone matches the shop phone, a member's phone, or a Telebirr account in another format (`+2519…` against `09…`) is refused.
- Two reviews from one buyer: count 1, average equals the newer rating; the shop list shows one entry.
- A buyer who becomes staff: their review is hidden and the numbers drop.
- The migration's recompute gives the same numbers as `refresh_shop_stats`.

## Limits

A seller with a second account, a different phone number, and a real delivered order can still rate their shop once. The per-buyer rule limits that to one vote per extra account. The admin can hide such reviews in the database; an admin review screen is the next step if this becomes a problem.
