# Delivery confirmation: the buyer approves what the seller or courier reports

## Why

Today an order reaches `delivered` only when the buyer presses "I received it" or a courier marks it delivered.
That leaves four gaps:

1. Most buyers never press the button. The order stays `shipped` for good: no rating request, a cash-on-delivery
   order never counts as paid, and it stays in the seller's open orders.
2. A buyer who did not get the order has no way to say so (the only problem button is for payment review).
3. A courier's "delivered" is never checked with the buyer. The seller can also open the courier link and mark
   their own order delivered, which inflates the shop's public "orders delivered" count
   (`shop_profile.delivered_count`), a number buyers use to judge whether to trust the shop.
4. No time is recorded for the handover, so nothing can act on how long an order has waited.

## User decisions (2026-12-28)

- The seller or the courier reports the delivery; the buyer is asked "Did you receive it?" and the delivery is
  confirmed automatically when the buyer does not answer.
- Waiting time: reminder after 1 day, automatic confirmation after 3 days.
- "No, I didn't receive it": the seller is told first; unresolved after 2 days, it goes to the admin.
- Automatically confirmed deliveries count in the shop's public delivered count.

## Design

### Statuses

Two new order statuses, between `shipped` and `delivered`:

| Status | Meaning | Entered when |
|---|---|---|
| `handed_over` | The seller or courier says the buyer has it; waiting for the buyer | Seller presses "Delivered" on a shipped order, or the courier marks it delivered |
| `problem` | The buyer says they did not receive it | Buyer presses "No, I didn't receive it" on a `handed_over` order |

`delivered` keeps its meaning (the delivery is settled) and is now reached only by: the buyer's "Yes" (from
`shipped` or `handed_over`), automatic confirmation of a `handed_over` order after 3 days, or the admin.

Everything that `delivered` triggers today moves with it and still runs exactly once, in
`orders.mark_delivered`: cash on delivery counted as paid, the friend-invite reward, the rating request, the
seller's "delivered" notification, and the public count.

### New order fields (migration 0028)

| Field | Meaning |
|---|---|
| `handed_at` | When the seller or courier reported the delivery (start of the 3-day wait) |
| `reminded_at` | When the buyer was reminded (so the reminder is sent once) |
| `problem_at` | When the buyer reported the problem (start of the 2-day wait before the admin sees it) |
| `escalated_at` | When the admins were told about the problem (so they are told once) |
| `confirmed_by` | `buyer`, `auto` or `admin` |

### Flow

1. Seller (bot or Mini App) presses "Delivered" on a `shipped` order, or the courier marks it delivered:
   status `handed_over`, `handed_at` = now. The courier link stops working, as today.
   The buyer gets: "The shop says order X was delivered. Did you receive it?" with
   **✅ Yes, I received it** and **❌ No, I didn't receive it**.
2. After 1 day with no answer: one reminder with the same buttons.
3. After 3 days with no answer: `delivered`, `confirmed_by = auto`. The buyer gets "We marked order X as
   delivered" with the rating buttons; the seller gets the usual delivered notification.
4. "No": status `problem`. The seller is told, with **Delivered now** (back to `handed_over` with a new
   3-day wait, so the buyer is asked again) and **Cancel order** (stock goes back, as for any cancellation).
   The buyer can still press "Yes" if the order arrives.
5. A `problem` order older than 2 days is sent to the admins once and appears in the admin's `/disputes`, next to the payment disputes, with
   **Mark delivered** (`confirmed_by = admin`) and **Cancel order**. Both sides are told the result.

A background task (the existing one-minute loop) does steps 2, 3 and 5 with one indexed query each.

### What changes where

- `app/services/orders.py`: the transitions above in one place (`hand_over`, `confirm`, `report_problem`,
  `resolve`), `SALE_STATUSES` and the open-order lists include the new statuses; `REFUSABLE` unchanged (a
  refused order never reaches `handed_over`).
- Courier (`courier.py`, `couriers.py`, the courier page): "delivered" calls `hand_over` instead of
  `mark_delivered`.
- Seller: "Delivered" button on shipped orders in the bot (`views.py`) and the Mini App (`seller_api.py`,
  `seller.js`); `problem` orders shown with their two buttons.
- Buyer: the two buttons in the bot (`buyer_order_kb`) and the Mini App order view (`api.py`, `index.html`).
- Admin `/disputes`: payment disputes and delivery problems.
- Texts in all four languages; a migration for the four fields and an index on (`status`, `handed_at`).
- Orders already `shipped` at deploy stay `shipped`; the buyer can confirm them as before, and the seller can
  now report them delivered.

## Alternatives considered

| Option | For | Against |
|---|---|---|
| Ask the buyer, confirm automatically after 3 days (chosen) | Works when the buyer is away or someone else receives the order; every order ends | A buyer who never answers cannot object later |
| Delivery code: the buyer tells the courier a 4-digit code | Proof of handover; a seller cannot fake it | Fails when the buyer's phone is off, someone else receives it, or the seller delivers in person; more steps at the door |
| Keep "buyer confirms only", add reminders | Smallest change | Orders of buyers who never answer still never end; no way to report a missing order |
| Keep `delivered` as the claim and add a "confirmed" flag | Fewer status changes | Ratings, rewards and the public count would fire on the claim and must be undone on a "No" |
| Count only buyer-confirmed deliveries publicly | Hardest to fake | Honest shops look much smaller, because most buyers never answer |

## Later

- Show the number of resolved "not received" problems on the shop's profile or to the admin, if fake deliveries
  appear.
- A delivery code for high-value cash-on-delivery orders, if couriers are found marking orders they did not
  deliver.
- Remind sellers of orders `shipped` for several days without a reported delivery.
