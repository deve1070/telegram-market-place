# Seller revenue features (steps M–U)

Goal: help sellers lose less money on cash on delivery, bring back past buyers, find new buyers, and sell more per
order. Automatic payment confirmation through Chapa is set aside: most sellers have no Chapa account.

Order of work, one local commit per step:

| Step | Feature | Plan gate |
|---|---|---|
| M | Refused cash-on-delivery orders: the buyer must pay first next time | all plans |
| N | Messages to past buyers | Basic 1 / week, Pro 3 / week (`broadcasts_per_week`) |
| O | Invite a friend: both get a discount | promotions (Basic, Pro) |
| P | Creator codes: orders, sales and commission per discount code, with a page for the creator | promotions |
| Q | "Sold" counts and shop stars on channel posts, the app and the chat | all plans |
| R | Flash sales: a sale price with an end time | promotions |
| S | Quantity deals: "2 items 5% off, 3 or more 10% off" | promotions |
| T | Printable QR poster and QR image | all plans |
| U | Paid "featured" placement for 7 days, bought like a plan | all plans |

## M. Refused cash-on-delivery orders

**Problem.** A buyer orders with cash on delivery, then refuses the parcel or doesn't answer. The seller pays the
courier for nothing.

**Mechanism.**
- A shipped cash-on-delivery order gets a "Buyer refused" action: in the seller's chat, in the dashboard, and on
  the courier page.
- It sets `Order.status = "refused"` and puts the stock back, because the courier brings the goods back. It also
  gives a discount code's use back, the same as a cancel.
- It adds a `CodBlock(shop_id, buyer_id, order_id)` row. While that row exists, `orders.place_order` refuses cash
  on delivery for that buyer in that shop (`CodNotAllowed`). The chat and the app hide the option and say why.
- The seller can remove the block ("Allow cash on delivery again") from the order card.
- `place_order` now also checks `shop.accept_cod`. Today only the app checks it; the chat relies on the button
  being hidden.
- A block applies only in the shop that recorded it.

**Alternatives considered.**
- *A shared score across shops.* It would warn other sellers too. But one seller's mistake or dispute would
  follow a buyer everywhere, with no appeal process. Rejected for now.
- *A count threshold (block after 2 refusals).* Most shops see a buyer only a few times, so one refusal is
  already the signal. The seller can lift the block. Rejected.

## N. Messages to past buyers

**Mechanism.**
- Recipients: buyers with at least one delivered order in the shop, who haven't stopped messages from it
  (`ShopOptOut`).
- The seller writes text and may attach one product. The bot shows the recipient count and asks to confirm.
- A `Broadcast` row is queued. The background loop sends it at about 20 messages a second, up to 600 a run, and
  keeps its place in `last_user_id`. Telegram allows about 30 messages a second per bot.
- Every message carries "🔕 Stop messages from this shop".
- Limits per 7 days come from `Plan.broadcasts_per_week` (Free 0, Basic 1, Pro 3).

**Alternatives.**
- *Send everything at once in the request.* Telegram returns flood errors above about 30 messages a second, and
  the request times out. Rejected.
- *Everyone who ever opened the shop.* They didn't buy, so a message is more likely to be unwanted. Rejected.

## O. Invite a friend

**Mechanism.**
- The seller turns it on with a reward (percent or fixed), for example 10%.
- A buyer with a delivered order gets a personal link: `/start f_<token>` (`FriendInvite`).
- A friend with no orders in that shop who opens the link gets a personal one-use code (`DiscountCode.user_id`
  set: only that user can use it). It is pre-filled at checkout.
- When the friend's first order is delivered, the inviter gets the same personal code.
- Codes reuse the discount machinery: one use, 60 days.

**Alternatives.**
- *A shared code per inviter.* Anyone could post it publicly, and the seller pays for buyers who would have come
  anyway. Rejected.
- *A reward when the friend orders, not when it's delivered.* Refused orders would earn rewards. Rejected.

## P. Creator codes

- `DiscountCode` gets `partner` (a name), `commission_percent`, `commission_paid` and `partner_token`.
- Earned commission = commission_percent × (subtotal − discount) of the delivered orders that used the code.
- The dashboard shows orders, sales, earned, paid and owed. "Record payment" sets paid to earned.
- `/k/<token>` is a read-only page for the creator with the same numbers, so they don't have to trust a
  screenshot.

## Q. "Sold" counts and stars

- Sold = the sum of quantities in the product's orders that weren't cancelled, refused or left unpaid.
- Shown from 3 sold; above 10, in steps: "10+", "50+", "100+", "500+". The steps also limit how often channel
  posts need editing.
- Stars are the shop's rating, shown from 3 reviews.
- On channel post captions (part of the post signature, so posts update), the product card in the chat, and the
  app.

## R. Flash sales

- `Product.sale_ends_at` (UTC). It is set together with old prices (compare-at) on the variants.
- The background loop ends due sales: each variant gets its old price back and the old price is cleared. Channel
  posts then update through the existing signature check.
- Captions and the app show "⏰ Sale ends 25 Dec, 20:00" in Ethiopian time (UTC+3, `settings.local_utc_offset`).

## S. Quantity deals

- `QuantityDeal(shop_id, min_qty, percent)`, up to 3 tiers. The best tier the cart's item count reaches applies
  to the items.
- A discount code then applies to what remains. `Order.deal_discount` is kept apart from `Order.discount` (the
  code's part), so order cards can show both lines.
- Free delivery compares against the items after both discounts.

## T. QR poster

- `segno` (pure Python, no image library) makes the QR code for `https://t.me/<bot>?start=shop_<slug>`.
- The bot sends a PNG to the seller. `/poster/<slug>` is a printable page with the shop name, the QR code and
  "Scan to order on Telegram" in English and Amharic.

## U. Featured placement

- `Shop.featured_until`. `plans.featured_ids` returns shops on a featured plan or with `featured_until` in the
  future.
- Bought like a plan: `SubscriptionInvoice.kind` = plan | boost. The admin approves it the same way.
- Price and days come from settings `BOOST_PRICE` (default 200) and `BOOST_DAYS` (default 7).
