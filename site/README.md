# Advert website

The public website for the marketplace bot: pages for sellers (features, pricing, guides, a help form) and a
directory of the shops that switched on "Show my shop on the website" in the bot. Next.js on Vercel; its own data
(help requests, testimonials, guides, visit counts) in Supabase; shop and product data read from the bot's
`/api/site/*` endpoints. The design is in `docs/dev_plans/advert_site.md`, the deployment steps in `DEPLOY.md`.

## Local run

1. Start the bot with `SITE_API_KEY` and `SITE_URL` set (for example `SITE_API_KEY=local-site-key`).
2. Start a local Supabase (Docker): `npx supabase start -x realtime,imgproxy,mailpit,postgres-meta,studio,edge-runtime,logflare,vector,supavisor`.
   It applies `supabase/migrations` and prints the URL and keys.
3. Copy `.env.example` to `.env.local` and fill it in with the bot's address and the printed Supabase values.
4. `npm install`, then `npm run dev` and open http://localhost:3000.

Admin: create a user in Supabase (Authentication → Users), add their email to `public.admins`, then sign in at
`/admin`.
