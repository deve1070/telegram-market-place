# Shop couriers: offers to the delivery people a seller knows

## Goal

Sellers already deliver through people they know: a friend with a motorbike, a ride driver, a cousin. Today the
seller phones around, then forwards the courier link (`/c/<token>`, see `app/services/courier.py`) to whoever says
yes. This feature lets the seller keep a list of their couriers in the bot. When an order is packed, every courier on
the list gets an offer in Telegram; the first to tap "Accept" gets the order, the offer disappears for the others, and
that courier moves the order on from their own chat (picked up, delivered, buyer refused).

## Decisions taken with the user (2026-12-25)

- Offers go out when the seller marks the order **packed**. The seller can also send them earlier from an accepted
  order with a "🛵 Find a courier" button.
- Before accepting, couriers see **area and money only**: shop and pickup address, the delivery zone or distance,
  the number of items, the delivery fee and the cash to collect. The buyer's name, phone, address and map pin go only
  to the courier who accepts.
- **Up to 10 couriers per shop on every plan.**
- If **no courier accepts within 5 minutes**, the seller is told, with buttons to send the offer again or get the
  courier link.

## How it works

Terms used below:

| Term | Meaning |
|---|---|
| courier | a Telegram user on a shop's list (`shop_couriers` row). One person can be a courier for several shops. |
| offer | the message sent to each available courier of the shop for one order (`courier_offers` row, so it can be edited later) |
| assigned courier | `orders.courier_id`: the courier who accepted; set once, under a row lock |
| offered_at | `orders.courier_offered_at`: when the offers went out; cleared once the seller has been warned or a courier accepted |

1. **Adding couriers.** Owner: "🛵 Couriers" in the shop menu → "Invite a courier" gives a one-time link
   `t.me/<bot>?start=courier_<token>`, valid 48 hours. The courier opens it and is added. Invites reuse the staff
   invite table with a new `role` column (`staff` | `courier`), so one accept function checks the token, expiry and
   one-time use for both. Couriers are not shop members: they don't see orders, products or money, and they can work
   for several shops. The owner can remove a courier; a courier can pause offers ("I'm off today") or leave a shop.
2. **Offering.** When an order becomes packed (chat or dashboard) and has no courier, `dispatch.offer` sends one
   message per available courier and stores its message id. The order's seller message shows "🛵 Offered to N
   couriers".
3. **Accepting.** The courier taps "✅ Accept". The order row is locked (`SELECT … FOR UPDATE`); if it is still
   packed or accepted, unassigned, and the courier is still on the list, `courier_id` is set. Every other offer
   message is edited to "Taken by another courier". The assigned courier gets the full order (items, address, phone,
   map pin, cash to collect) with buttons. The shop's members are told who took it.
4. **Delivering.** The assigned courier's buttons:
   - "📦 Picked up": the order moves to shipped and the buyer is told, as when the seller moves it.
   - "✅ Delivered": the same as the courier page's "Mark delivered" (`courier.mark_delivered`), including the
     delivered notifications.
   - "↩️ Buyer refused" (cash on delivery only): the same as the courier page's refusal (`courier.mark_refused`).
   - "🙅 I can't deliver it": the courier is unassigned and the offer goes again to the others.
5. **Nobody accepts.** The once-a-minute background loop finds packed orders with offers older than 5 minutes and no
   courier, tells the shop members, and clears `courier_offered_at` so they are told once.
6. **Cancelled.** If the seller cancels an order that has offers out, the offers are edited to "Cancelled" and an
   assigned courier is told.

**Seller dashboard (Mini App).** Settings → Couriers lists the couriers (paused ones marked), with Remove and an
invite link (owner only, like the rest of Settings). Each order card shows who is delivering, or that the offer is
waiting, and a "Find a courier" / "Offer it again" button (owner and staff). The chat and the dashboard share
`dispatch.find_courier` and `dispatch.remove_courier` in `app/bot/dispatch.py`.

The courier link stays: it is for a courier without Telegram, or someone not on the list. It is a separate way to
deliver, not a fallback for this one.

## Changes

- `app/models.py` and migration `0020_shop_couriers`: `shop_couriers`, `courier_offers`, `staff_invites.role`,
  `orders.courier_id`, `orders.courier_offered_at`.
- `app/services/members.py`: invites take a role; `accept_invite` adds a staff member or a courier.
- `app/services/dispatch.py` (new): list, add, remove, pause couriers; make the offer list; accept under a lock;
  release; due warnings.
- `app/bot/dispatch.py` (new): the Telegram side (send offers, edit them, courier buttons), called from the order
  status handlers in the chat and the dashboard through one function, `after_status_change`.
- `app/bot/handlers/couriers.py` (new): the owner's courier menu and the courier's buttons.
- `app/webapp/seller_api.py` and `app/webapp/static/seller.js`: the dashboard's courier list, invite, remove and
  "Find a courier"; order cards show the courier.
- `app/bot/handlers/start.py`: the `courier_` deep link.
- `app/bot/main.py`: the 5-minute warning in the background loop.
- Texts in en, am, om, ti.
- Tests: `tests/test_couriers.py`.

## Alternatives considered

| Option | For | Against |
|---|---|---|
| **Offer to all, first to accept wins (chosen)** | Fast; matches how sellers already ask around; no ranking logic | Couriers race; a slow courier never gets orders |
| Seller picks one courier per order | Seller decides; no race | One more step per order; the seller has to know who is free |
| Round-robin: offer to one courier at a time, next one after N minutes | Fair; no race | Slow when couriers are busy; needs a timer per courier |
| Couriers as shop staff (`shop_members` role "courier") | Reuses membership | A user can belong to one shop only, but couriers often work for several; staff can see orders and products |
| Offer on "placed" | Fastest | Couriers would accept orders still to be confirmed, paid or packed, or later cancelled |

## Not in this step

- Courier pay and cash settlement between the seller and the courier (they settle as today; the offer shows the
  delivery fee and the cash collected).
- Live location tracking.
- Couriers shared between shops through a public marketplace of couriers.
