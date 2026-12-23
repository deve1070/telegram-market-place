# Seller growth features and Railway deployment

## Goal

Make the bot the place where a Telegram channel seller does their daily work: posting products to the channel,
answering buyers, running promotions, handing orders to couriers, and seeing how the shop is doing. Then run it on
Railway, with database changes and backups that are safe for real sellers' data.

## Terms

| Term | Meaning |
|---|---|
| member | A person who works for a shop: the owner, or a helper (staff) the owner invited |
| owner | The member who registered the shop. Only the owner manages money, plan, staff and shop settings |
| channel post | A message the bot posted in a seller's Telegram channel for one product |
| sync loop | The existing once-a-minute background job (`expiry_loop` in `app/bot/main.py`), extended with more tasks |
| thread | One buyer's conversation with one shop through the bot ("Ask the seller") |

## Order of work

Each step is built, tested, and kept working before the next one starts.

| # | Step | Why this position |
|---|---|---|
| A | Railway deployment, Alembic migrations, daily backup | Everything after changes the database; migrations must be safe first |
| B | Shop members (owner + staff) | Changes who counts as "the seller" everywhere; later features notify members, not just the owner |
| C | Product links (`/start p_<id>`, app `?product=<id>`) | Channel posts and inline sharing both need a link that opens one product |
| D | Channel integration | The main reason a channel seller would rent this |
| E | Ask the seller | Questions arrive before sales |
| F | Promotions: sale price, discount codes, free delivery above an amount | |
| G | Back-in-stock alerts, cart reminder (carts from the app are saved on the server) | |
| H | Low-stock alerts, weekly summary, order export | |
| I | Courier link, distance-based delivery fee | |
| J | Inline sharing (`@bot shoes` in any chat) | |
| K | Paid features per plan, seller referrals, admin revenue figures | Gates the features above, so it comes after them |
| L | More languages (Afaan Oromo, Tigrinya) | Last: it touches every text, so all texts should exist first |

## A. Railway, migrations, backup

**Railway.** Railway provides `PORT`, `RAILWAY_PUBLIC_DOMAIN`, and for Postgres a private `DATABASE_URL` in the
`postgresql://` form ([variables reference](https://docs.railway.com/variables/reference)).
- **Settings:** the web port is read from `PORT`. The public address comes from `RAILWAY_PUBLIC_DOMAIN` when
  `WEBHOOK_BASE_URL` is not set. A `postgresql://` or `postgres://` database URL is turned into the
  `postgresql+asyncpg://` form the app uses.
- **`railway.json`:** builds the existing Dockerfile and health-checks `/health`.
- **`RAILWAY.md`:** step-by-step guide.

**Alembic.** Today `init_db` runs `create_all` plus a growing list of hand-written `ALTER` statements and two one-off
data migrations.
- **Replacement:** `alembic upgrade head` at startup. Revision 1 is the current full schema. Every later step adds a
  revision.
- **Already-existing databases:** a database that already has tables but no Alembic record (your local one) is
  recorded as being at revision 1 without changes.
- **Removed:** the hand-written statements and their old-schema test (`tests/test_legacy_migration.py`). Their only
  purpose was upgrading databases created before revision 1, and the only such database (your local one) is already
  upgraded.

**Backup.** Railway's own Postgres backups depend on the plan and aren't documented as automatic, so the bot makes
its own copy too.
- **What runs:** once a day the sync loop runs `pg_dump`, compresses it, and sends it as a file to the chat given in
  `BACKUP_CHAT_ID` (for example your own Telegram account). The image gets `postgresql-client` for this.
- **Off by default:** the dump contains buyers' phones and addresses, so it stays off until you set `BACKUP_CHAT_ID`.
- **Size limit:** files above Telegram's 50 MB bot limit are reported instead of sent.

| Alternative | Decision |
|---|---|
| Keep the hand-written `ALTER` list | Rejected: every column type change or rename needs custom SQL, with no record of what ran |
| Railway's backups only | Rejected as the only copy: not confirmed for every plan |
| Backups to S3-compatible storage | Better for large databases, but needs an account and keys; can be added later |

## B. Shop members

- **New table `shop_members`** (`shop_id`, `user_id`, `role`: owner | staff). A user belongs to at most one shop.
  `Shop.owner_id` stays as the owner. All "is this user the seller" checks (`catalog.get_shop_by_owner`, 10 places)
  are replaced by `get_membership(user)`, which returns the shop and the role.
- **Owner only:** payment accounts, shop info and profile, plan, verification, staff.
- **Owner and staff:** orders, products, payment confirmation, buyer questions.
- **Invites:** the owner creates a one-time invite link `t.me/<bot>?start=staff_<token>`, valid 48 hours. Opening it
  makes that person staff. The owner can remove staff.
- **Notifications** that went to the owner (new order, payment to confirm) go to every member.

| Alternative | Decision |
|---|---|
| Share one Telegram account | What sellers do today; no record of who did what |
| Per-person permission checkboxes | More flexible than two roles, more to explain; two roles cover small shops |

## C. Product links

- `t.me/<bot>?start=p_<id>` opens the product card in the chat.
- `/app?product=<id>` opens it in the app.
- Hidden products and inactive shops show "no longer available".

## D. Channel integration

**Connecting a channel.** The seller adds the bot to their channel as an admin with the right to post and edit
messages. Telegram then tells the bot who added it, so the bot links the channel to that person's shop and confirms
in the chat. No codes need to be typed. Removing the bot from the channel unlinks it.

**Posting.** "📢 Post to channel" on a product (in chat and in the dashboard):
- **What is posted:** the cover photo with a caption (title, price, short description) and a **🛒 Buy** button
  opening the product link (C).
- **Why one photo, not an album:** an album can't carry buttons, and the button is the point of the post. The
  caption says "📷 N photos" so buyers know there are more.

**Keeping posts current.** The sync loop compares each post's caption and button with what the product would show
now. If they differ (sold out, back in stock, new price, product hidden), the post is edited. One check covers every
way stock or price can change (orders, cancellations, expiry, seller edits). The alternative, hooking each of those
code paths, would miss the next one someone adds. Posts are edited within about a minute.

**Importing old posts.** The seller forwards a post from their channel to the bot, or an album post (all its photos
arrive). The bot:
1. takes the photos (up to 8);
2. uses the first caption line as the title and the rest as the description;
3. finds a price in the caption ("1500 ETB", "1,500 ብር", "Price: 1500");
4. asks only for what's missing (price), then stock, condition, brand and category, as in the normal add flow.

The bot can't add a Buy button to the original post: Telegram only lets bots edit their own messages. So it offers
to post the imported product as a new post.

| Alternative | Decision |
|---|---|
| Album post + separate message with the button | Two messages per product; the button message gets separated from the photos as the channel scrolls |
| Seller types the channel username | Error-prone, and the bot still needs admin rights; the "added as admin" event gives both at once |
| Mini App direct link (`t.me/bot/app?startapp=`) as the Buy button | Needs a short name registered in BotFather first; the chat link always works. Can be switched later |

## E. Ask the seller

- **Asking:** "💬 Ask the seller" on every product card (chat and app). The buyer types a question. The bot sends it
  to every shop member, with the product name and buttons for **Reply** and three quick answers ("✅ Available",
  "❌ Sold out", "🚚 Delivery tomorrow").
- **Replying:** the answer goes back to the buyer, who can reply again. Neither side's phone number or username is
  shared.
- **Records:** table `threads` (shop, buyer, product, last message time) and `thread_messages` (sender side, text).
- **Abuse limits:** 10 messages per buyer per shop per hour. A member can block a buyer from asking that shop.

## F. Promotions

- **Sale price:** `ProductVariant.compare_at_price` (optional, must be above the price). Lists and cards show the old
  price struck through.
- **Discount codes:** table `discount_codes` (shop, code, percent or fixed amount, minimum order, uses allowed, uses
  so far, expiry, active). The buyer enters a code at checkout (chat and app).
  - **Pricing:** the discount comes off the item subtotal, before delivery.
  - **Use counting:** a use is counted when the order is placed, under a row lock so the last use can't be taken
    twice. A cancelled order gives the use back.
  - **Records:** `Order.discount` and `Order.discount_code` keep what was applied.
- **Free delivery above an amount:** `Shop.free_delivery_over` (optional). When the subtotal after discount reaches
  it, delivery is free, and the checkout shows "free delivery from X".
- **Order total:** subtotal − discount + delivery fee.

## G. Back-in-stock alerts and cart reminders

- **Back in stock:** "🔔 Tell me when it's back" on sold-out variants (chat and app) creates a `stock_alerts` row.
  The sync loop sends one message per alert when the variant has stock again, then deletes it.
- **Cart reminder:** one reminder when a cart hasn't changed for 24 hours. A "Stop reminders" button sets
  `User.reminders_off`.
- **App carts:** these live only in the browser today, so the app now saves its cart to the server whenever it
  changes (`PUT /api/cart`). The server cart is then the one cart for both chat and app, and reminders work for both.
- **No mass messages from sellers:** sellers can't message all past buyers, because one seller's spam could get the
  shared bot restricted by Telegram.

## H. Insights

- **Low stock:** when a variant falls to `Shop.low_stock_at` (default 2) or below, members get one alert. It isn't
  repeated until the stock goes back above that.
- **Weekly summary:** Monday 09:00 Addis Ababa time, to every member: orders and revenue for the week compared with
  the week before, top 3 products, most viewed products, and low-stock variants. Views are counted when a product
  card or product page is opened (`Product.views`, plus a weekly snapshot for the comparison).
- **Order export:** "📄 Export orders" (chat and dashboard). The bot sends a CSV file with one row per order line
  (date, code, status, payment, buyer, phone, address, item, variant, quantity, price, discount, delivery, total).
  Sending it in the chat avoids file downloads inside the Mini App, which some Telegram apps don't support.

## I. Delivery

- **Courier link:** "🛵 Send to courier" on an accepted order creates a page `/c/<token>` (random, valid 7 days). It
  shows the items, address, map pin, buyer phone, and the amount to collect for cash on delivery.
  - **No login:** the courier needs no Telegram login. Anyone holding the link can see that one order, so the link is
    long and random and stops working once the order is delivered or cancelled.
  - **Delivering:** the page has **Mark delivered**. That sets the order delivered (and paid, for cash on delivery)
    and tells the buyer and the members.
- **Distance-based fee:** the shop sets a pickup pin (in the profile), a base fee, a fee per km, and a maximum
  distance.
  - **With a buyer pin:** the fee is base + per-km × straight-line distance, rounded up to the next km. Straight-line
    is shorter than the road distance; the help text tells sellers to set the per-km rate with that in mind.
  - **Too far:** beyond the maximum distance, the bot says the shop doesn't deliver there.
  - **Without a pin:** the location stays optional, so a buyer who gives no pin chooses a zone as today. A shop with
    distance pricing should also keep at least one zone; the dashboard says so.

## J. Inline sharing

- **How it works:** typing `@<bot> <words>` in any chat lists matching products with photos. A shop member sees their
  own shop's products; anyone else sees products from all active shops. Choosing one sends a product card with a
  Buy button.
- **Setup:** you switch inline mode on once in @BotFather (`/setinline`). The guide says how.

## K. Plans, referrals, admin figures

**Paid features.** `Plan` gets `max_staff`, `channel_posts_per_day`, `promotions` and `insights`. Proposed defaults
(editable later):

| | Free | Basic | Pro |
|---|---|---|---|
| Products | 10 | 100 | unlimited |
| Staff (besides owner) | 0 | 1 | 3 |
| Channel posts per day | 3 | 30 | unlimited |
| Discount codes, sale prices | no | yes | yes |
| Weekly summary, low-stock alerts, export | no | yes | yes |
| Featured in the shop list | no | no | yes |

**Referrals.**
- **Link:** every shop gets `t.me/<bot>?start=ref_<slug>`. A shop registered after opening it records the referrer.
- **Reward:** when the referred shop pays its first plan invoice, the referrer gets 30 days added to its paid plan.
  If the referrer is on Free, it gets 30 days of Basic.

**Admin figures.** The admin panel already shows platform stats. It gains plan revenue over 30 days and a list of
shops whose plan ends within 7 days.

## L. More languages

- **What changes:** a language list in one place (`app/i18n.py`). Afaan Oromo (`om`) and Tigrinya (`ti`) are added
  to the bot texts and the app texts. Missing texts fall back to English, which `t()` already does.
- **Translation quality:** I write the translations, but they need review by a native speaker before real sellers
  see them (see the open question).

## Not doing, and why

- **Payment through Telegram (Stars or payment providers):** Telegram Stars are for digital goods only. Card payment
  providers available in Ethiopia would need checking first.
- **Editing the seller's own old channel posts:** Telegram doesn't allow bots to edit messages they didn't send.

## Tests

Every step adds tests at the same levels as today: chat flows through the fake Telegram harness, the API against a
real Postgres, and the browser test for app changes. Railway settings get unit tests (URL conversion, port, domain).
Migrations are tested by upgrading an empty database to head and by recording an existing one.
