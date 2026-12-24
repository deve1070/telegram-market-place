# Deploying the advert website

Three pieces: the bot (Railway, already running), the site's database (Supabase), the site itself (Vercel). Do the
steps in this order; each one needs a value from the one before.

## Before you start: Vercel's plan

Vercel's free Hobby plan is for non-commercial personal use only; any commercial use needs the Pro plan (about
20 USD a month at the time of writing). An advert site for a paid service is commercial use. Check the current
terms at https://vercel.com/docs/limits/fair-use-guidelines and choose the plan before you deploy. The site itself
works the same on both plans.

## 1. The bot (Railway)

1. Make a long random key, for example with `openssl rand -hex 32`.
2. In the bot's Railway service, add the variables:
   - `SITE_API_KEY` = that key
   - `SITE_URL` = `https://market.fidelhub.com` (or the subdomain you choose)
3. Deploy. The bot updates its database (migration 0019 adds the sellers' website switch). From now on sellers see
   "Show my shop on the website" under "🔗 Share my shop link" and in the dashboard settings.

## 2. Supabase

1. Create a project at https://supabase.com (choose the region closest to your visitors). Keep the database
   password somewhere safe.
2. Create the tables. Either:
   - in the project's SQL Editor, paste and run `supabase/migrations/20261224000000_site.sql`; or
   - from this folder: `npx supabase login`, `npx supabase link --project-ref <project ref>`, `npx supabase db push`.
3. Stop strangers from creating accounts: Authentication → Sign In / Providers → turn off "Allow new users to sign
   up". (They could not see anything without being an admin, but there is no reason to allow it.)
4. Create your admin account: Authentication → Users → Add user → Create new user (email, password, auto confirm).
   Then in the SQL Editor:
   ```sql
   insert into public.admins values ('your-email@example.com');
   ```
   The email must be in lower case.
5. Note from Project Settings → API (or API Keys): the project URL, the anon (publishable) key and the
   service_role (secret) key.

A free Supabase project pauses after 7 days without database activity. The site's daily cron job (step 3) keeps it
active. A free account can have at most 2 active projects; if both are used by other apps, use another account or a
paid plan.

## 3. Vercel

1. New Project → import the GitHub repository → Root Directory: `site` (Vercel detects Next.js).
2. Environment variables (Production):

   | Name | Value |
   |---|---|
   | `BOT_API_URL` | the bot's public address, e.g. `https://your-bot.up.railway.app` |
   | `SITE_API_KEY` | the same key as the bot's `SITE_API_KEY` |
   | `BOT_USERNAME` | the bot's username without @, e.g. `dirmaketbot` |
   | `SITE_URL` | `https://market.fidelhub.com` |
   | `NEXT_PUBLIC_SUPABASE_URL` | Supabase project URL |
   | `NEXT_PUBLIC_SUPABASE_ANON_KEY` | Supabase anon (publishable) key |
   | `SUPABASE_SERVICE_ROLE_KEY` | Supabase service_role (secret) key |
   | `CRON_SECRET` | any long random string (`openssl rand -hex 32`) |

3. Deploy.
4. The subdomain: Project → Settings → Domains → add `market.fidelhub.com`. Vercel shows a DNS record, normally a
   `CNAME` with the name `market` and the value `cname.vercel-dns.com`. Add exactly that record at the company that
   hosts the DNS for fidelhub.com. Your other fidelhub.com apps keep their own records and are not affected.
   Vercel issues the HTTPS certificate by itself once the record is visible (minutes to a few hours).
5. The cron job in `vercel.json` (daily, 06:00 UTC) starts working on its own; Vercel sends `CRON_SECRET` with it.

## 4. Check

- Open the site: the home page shows live numbers once shops exist, `/pricing` shows the plans from the bot.
- In the bot, as a shop owner: "🔗 Share my shop link" → "🌐 Show my shop on the website". Within 5 minutes the shop
  appears at `/shops`.
- Send the help form at `/help`: every admin in the bot's `ADMIN_IDS` gets a Telegram message, and the request shows
  at `/admin`.
- In Google Search Console, add the site and submit `https://market.fidelhub.com/sitemap.xml`.

## How fresh the pages are

Shop lists, shop and product pages read the bot's data through a cache that refreshes every 5 minutes; the home
page numbers and the plans every 10 minutes. Testimonials and guides change at once when saved in `/admin`.

## Ad links

Add `?src=<name>` to links in ads and posts, for example `https://market.fidelhub.com/?src=tiktok`. Visits, button
taps and help requests are then counted per source in `/admin`.
