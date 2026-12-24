# Advert site for the marketplace bot

## Goal

A public website on a subdomain of fidelhub.com (`market.fidelhub.com` unless the user picks another name; it is
read from one setting) that does two jobs:

1. **Sell the bot to traders.** Telegram sellers learn what the bot does, see proof that it works (live numbers,
   real shops, testimonials), compare plans, and open the bot or ask for help setting up.
2. **Bring buyers to the shops.** Shops that opt in get a page on the site with their products. Each product has
   a "Buy in Telegram" button that opens the product card in the bot. Google can index these pages, so sellers
   get search traffic they cannot get from a Telegram channel alone. This becomes a reason to use the bot.

Languages: English and Amharic. Hosting: the site and its server code on Vercel, the site's own data on
Supabase. The bot stays on Railway and remains the only owner of shop, product and order data.

## Pieces and how they talk

```
 visitor ──> Vercel: Next.js (pages + server routes) ──> Railway: bot, /api/site/* (read-only + notify)
                     │
                     ├──> Supabase: Postgres (leads, testimonials, posts, events), Auth (admin login),
                     │              Storage (testimonial photos, blog images)
                     │
                     └── product photos and shop logos: the site's own /img routes fetch them from the bot's
                         public image endpoints (/api/photos/{id}, /api/shops/{id}/logo) and Vercel's CDN keeps
                         them for a day (s-maxage), so the bot sends each picture about once a day
```

- **Bot (Railway)** gets a small set of new endpoints under `/api/site/`, protected by a shared key
  (`SITE_API_KEY`). Only the site's server code calls them. They return public facts only: no phone numbers, no
  buyer data, no order details.
- **Site (Vercel)** is one Next.js (App Router) project:
  - Marketing pages are static.
  - Every read from the bot goes through Next.js's data cache ("use cache"): shop lists, shop and product data
    refresh at most every 5 minutes, stats and plans every 10 minutes, so the bot sees a bounded number of requests
    no matter how many people visit.
  - Shop, product and guide pages render on each request from that cached data. Building them ahead
    (`generateStaticParams`) would make every build depend on the bot and Supabase being reachable, and Next.js 16
    refuses a build whose list is empty (a new deployment has no listed shops and no guides yet). The full HTML is
    still served to Google.
  - Server routes and server actions do the backend work: the help form, page events, admin actions. They run
    on Vercel's serverless functions, which start on each request in well under a second, so there is no
    sleeping server.
  - The bot key and the Supabase service key exist only in server code, never in the browser.
- **Supabase** holds the data that has nothing to do with selling: leads from the help form, testimonials, blog
  posts and page event counts. Row-level security allows the public to read only published testimonials and posts;
  everything else is read and written by the site's server code or by signed-in admins.

### Keeping the free Supabase project active

Supabase pauses a free project after 7 days without database activity, and allows 2 active free projects per
account. A Vercel cron job (`/api/cron/keepalive`, once a day, allowed on Vercel's free plan) runs a small query, so
the project never reaches 7 quiet days. If the user's 2 free projects are already used by other apps, this site
needs a new Supabase account or a paid plan.

### Why the site does not read the bot's database directly

A direct database connection from Vercel would expose every table (buyers' phones, addresses, payments) to a
second service and tie the site to the bot's schema. The `/api/site/*` endpoints are the single place that
decides what is public. When the bot's schema changes, only those endpoints change.

### Why the bot token stays in the bot

The help form must message the admins on Telegram. Instead of giving the site the bot token, the site's server
calls `POST /api/site/notify` on the bot, which sends the message to `ADMIN_IDS`. The token lives in one place.

## Pages

All pages exist in English at `/…` and in Amharic at `/am/…`, with a language switch that keeps the current page.

### For sellers

| Page | Content |
|---|---|
| `/` Home | Opening section with a phone mockup and the "Open the bot" button; the problems sellers have today; live numbers (shops, products, orders delivered); main features; showcase of a few real shops; testimonials; plans; questions and answers; final call to action. Empty sections are hidden. |
| `/features` | One section per feature with a screenshot or short screen recording: shop in Telegram, channel posting, order handling, payments, questions, promotions (codes, flash sales, quantity deals, creator codes), past-buyer offers, invite a friend, sold counts and stars, delivery, helpers, insights, QR poster. |
| `/pricing` | Free, Basic and Pro read live from the bot's plan table, plus featured placement (price and days from the bot's settings). States that the platform takes 0% of sales and that buyers pay sellers directly. |
| `/how-it-works` | Three steps for sellers, and what buyers see. |
| `/calculator` | Earnings estimate: products posted per week, average price, share of inbox orders lost today. Shows the money lost per month and compares it with the plan price. Runs in the browser only. |
| `/help` | "Help me set up my shop" form: name, Telegram username or phone, what they sell, city. Stored in Supabase and sent to admins on Telegram at once. |
| `/blog`, `/blog/[slug]` | Guides such as "How to sell on Telegram in Ethiopia". Written in the admin page. |
| `/r/[slug]` | Seller referral page: "<Shop name> invites you to sell on Telegram". The button opens `t.me/<bot>?start=ref_<slug>`, the referral link the bot already uses. |

### For buyers

| Page | Content |
|---|---|
| `/shops` | Directory of opted-in shops: logo, name, city, stars, number of products, verified badge. Filter by city and category, search by name. |
| `/shops/[slug]` | Shop page: cover, logo, description, city, hours, delivery and returns note, stars, quantity deals, products in a grid. "Open shop in Telegram" opens `t.me/<bot>?start=shop_<slug>`. |
| `/p/[id]` | Product page: photos, price (with the old price crossed out and the flash sale end time if there is one), options, sold count, shop. "Buy in Telegram" opens `t.me/<bot>?start=p_<id>`. |

Every page gets proper titles, descriptions and a preview image for Telegram and Facebook link previews. Product
and shop pages get structured data (schema.org `Product` and `Store`) so Google can show price and rating.
A sitemap lists all shop and product pages.

### Admin

`/admin`, signed in with Supabase Auth (email and password). Only emails listed in the `admins` table get in;
row-level security enforces the same rule in the database, so a signed-in non-admin cannot read leads even by
calling Supabase directly.

- Help requests: list, mark contacted.
- Testimonials: add, edit, hide (quote in English and Amharic, seller name, shop slug, photo).
- Blog posts: write in Markdown, English and Amharic, publish or unpublish.
- Page events: visits and button clicks per day, per page and per ad source (`?src=tiktok`).

Shops are not moderated here. Hiding a shop from the site is done the same way it is today in the bot (suspension),
or by the seller turning off the site switch.

## Bot changes

1. **Opt-in switch.** New column `shops.on_website` (boolean, default false, migration 0019). The seller turns it
   on in the dashboard settings and in the chat shop settings ("Show my shop on the website"). A shop appears on
   the site only if it is active, has the switch on, and has at least one visible product. Default off, because
   showing a seller's shop on a public website is a new kind of publicity they did not agree to before.
2. **`/api/site/*` endpoints** (new module `app/webapp/site_api.py`, key checked on every request):
   - `GET /api/site/stats`: active shops, visible products, delivered orders.
   - `GET /api/site/plans`: plan table and featured placement price and days.
   - `GET /api/site/shops?city&category&q&page`: opted-in shops (public fields only), and the cities and
     categories that have at least one such shop, for the filters.
   - `GET /api/site/shops/{slug}`: one shop with its profile, categories and deals.
   - `GET /api/site/shops/{slug}/products?category&page`: a page of its visible products (the same query as the
     Mini App, `catalog.shop_products_page`), with sold counts from `social_proof`.
   - `GET /api/site/products/{id}`: one visible product of an opted-in shop.
   - `GET /api/site/sitemap`: slugs and product ids of everything listed, with last-changed times.
   - `GET /api/site/referrer/{slug}`: shop name for a referral page (any active shop; the referral link already
     works for every shop in the bot).
   - `POST /api/site/notify`: sends a help request to the admins.
   The product and shop JSON is built from the same functions the storefront uses (`api.product_json` and the
   shop detail builder), extended where needed, so prices, flash sales and sold counts match the Mini App exactly.
3. **Settings:** `SITE_API_KEY`, and `SITE_URL` (used in the bot's "Share my shop" message to add the web page link
   when the shop is on the website).

## Repository layout

A new top-level folder `site/` in this repository, the Vercel project root:

```
site/                Next.js app
site/supabase/       SQL migrations for the site database (Supabase CLI layout)
```

One repository keeps the bot endpoints and the site that uses them in the same commits.

## Deploy

1. Bot on Railway: set `SITE_API_KEY` and `SITE_URL`, deploy (runs migration 0019).
2. Supabase: create a project, apply `site/supabase/migrations` (`supabase db push`), create the first admin user
   and add their email to `admins`.
3. Vercel: new project with root `site/`; environment `BOT_API_URL`, `SITE_API_KEY`, `BOT_USERNAME`,
   `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, `CRON_SECRET`,
   `SITE_URL`.
4. DNS at the fidelhub.com provider: a `CNAME` record for the subdomain pointing to Vercel; add the subdomain in
   the Vercel project. The other fidelhub.com apps are not touched.
5. A `site/DEPLOY.md` with these steps.

## Order of work

Each step is tested and committed on its own.

1. Bot: `on_website` switch, `/api/site/*` endpoints, tests.
2. Site: Next.js project, Supabase migrations, bot client with caching, layout, language switch.
3. Site: home, features, pricing, how it works, help form (Supabase + Telegram notify).
4. Site: shop directory, shop and product pages, sitemap, structured data, link previews.
5. Admin: login, leads, testimonials, blog; blog pages on the site.
6. Calculator, referral pages, page events and ad sources, keep-alive cron.
7. Deploy guide; local run against the local bot.

## Alternatives considered

| Option | For | Against |
|---|---|---|
| **Chosen: Next.js on Vercel (pages and server code) + Supabase (database, admin login, storage) + read-only endpoints on the bot** | Two services; no sleeping server; admin login and access rules come ready from Supabase; the site cannot overload or break the bot; one place decides what is public. | Backend code in TypeScript, separate from the Python bot; Supabase free plan pauses after 7 quiet days (handled by the daily cron) and allows only 2 free projects. |
| Backend as Supabase Edge Functions | Backend sits next to the database. | A third thing to deploy and test, in Deno; Next.js already runs server code on Vercel, so it adds nothing. Caching bot responses is harder there than with Next.js page caching. |
| FastAPI on Render + Neon | Python backend like the bot. | Render's free plan stops the service when idle and the next request waits for it to start; three deployments. |
| Static site on Vercel, all backend features on the bot | Fewest parts. | Advert traffic and admin features land in the bot's server; blog and leads mixed into the shop database. |
| Astro instead of Next.js | Lighter pages, less JavaScript. | The directory, admin and form need more interactive parts, which Next.js handles in one framework; Vercel supports Next.js best. |
| Site reads the bot database directly | No bot changes. | Exposes all private tables to a second service; ties the site to the bot's schema. |
| Shops listed on the site by default (opt-out) | Fuller directory from day one. | Publishes sellers on a public website without asking; some sell from home and may not want it. |

## Hosting cost

Vercel's free Hobby plan is for non-commercial personal use only (https://vercel.com/docs/limits/fair-use-guidelines);
an advert site for a paid service needs the Pro plan. Supabase's free plan is enough at the start.

## Questions still open

- The site's brand name: the pages say "Dirmaket" (from the bot's username @dirmaketbot); it is one entry in each
  of `site/lib/dict/en.ts` and `am.ts`.

- The subdomain name (default `market.fidelhub.com`).
- Who writes the first testimonials and blog posts (they can start empty; the home page hides empty sections).
- Screenshots and screen recordings for the features page: taken from the local bot with demo data.
