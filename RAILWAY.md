# Deploying on Railway

The bot runs as one Railway service built from this repository's `Dockerfile`, next to a Railway **Postgres** and a
Railway **Redis**. Railway gives it a public HTTPS address, which Telegram uses for webhooks and buyers use for the
Mini App.

```
Telegram ──HTTPS──► bot service (webhook + Mini App, $PORT) ──► Postgres
                                                          └──► Redis (chat steps, spam limits)
```

## 1. Create the project

1. In Railway: **New Project → Deploy from GitHub repo**, pick this repository. Use the branch you want live
   (for example `main`). The first build may fail because the variables below are missing; that's expected.
2. In the same project: **New → Database → PostgreSQL**, then **New → Database → Redis**.

## 2. Give the bot service a public address

Bot service → **Settings → Networking → Generate Domain**. Railway then sets `RAILWAY_PUBLIC_DOMAIN`
(e.g. `yourbot.up.railway.app`), and the bot uses it for its webhook and the Mini App automatically.

If you use your own domain instead, add it there and set `WEBHOOK_BASE_URL=https://your.domain`; that takes
precedence.

## 3. Variables (bot service → Variables)

| Variable | Value |
|---|---|
| `BOT_TOKEN` | from @BotFather. Use a **different** bot for testing on your computer: running locally in polling mode removes the live bot's webhook |
| `ADMIN_IDS` | your numeric Telegram id (from @userinfobot), comma-separated for several admins |
| `WEBHOOK_SECRET` | random, 16+ characters of letters, digits, `_` or `-`. Generate one: `openssl rand -hex 24` |
| `DATABASE_URL` | `${{Postgres.DATABASE_URL}}` (Railway's private address; the bot converts it to the form it needs) |
| `REDIS_URL` | `${{Redis.REDIS_URL}}` |
| `BACKUP_CHAT_ID` | optional, your numeric Telegram id: a database backup is sent to you every night (see 6) |
| `PLATFORM_ACCOUNTS` | where sellers pay you for plans, e.g. `telebirr|0911223344|Your Name` |
| `BOOST_PRICE`, `BOOST_DAYS` | optional: featured placement sold on its own, default 200 ETB for 7 days (`BOOST_PRICE=0` stops offering it) |
| `SITE_API_KEY`, `SITE_URL` | optional: the advert website (see `site/DEPLOY.md`). `SITE_API_KEY` is a long random secret shared with the website; `SITE_URL` its address, e.g. `https://market.fidelhub.com`. Empty = the website endpoints and the sellers' website switch are off |

The payment-check variables from `.env.example` (`TELEBIRR_RECEIPT_BASE`, `VERIFIER_PROXY`, …) work the same way.

Do not set `PORT`: Railway sets it and the bot listens on it.

## 4. Deploy and check

After a deploy:
- the log shows `webhook registered for https://…`;
- `https://<your domain>/health` answers `{"ok": true}` (Railway checks this before switching traffic to a new version);
- `/start` in the bot answers, and the 🛍 Shop button opens the Mini App.

Database changes are applied automatically at startup (migrations in `app/migrations`), before the bot accepts
updates.

## 5. One-time settings in @BotFather

- **Inline sharing** (`@yourbot shoes` in any chat lists products): send `/setinline` to @BotFather, pick your bot,
  and give a placeholder such as `Search products…`.
- **Channel posting**: nothing to set up here. Each seller adds the bot as an admin of their own channel; the bot
  links it automatically.

## 6. Backups

With `BACKUP_CHAT_ID` set, the bot sends a compressed database dump to that chat every night at 03:00 Addis Ababa
time. Keep that chat private: the file contains buyers' names, phones and addresses.

To restore into an empty database:

```
gunzip -c market-YYYY-MM-DD.sql.gz | psql "<the database's public URL from Railway>"
```

Files above 50 MB (Telegram's limit for bots) are not sent; the bot tells you instead, and it's time for another
backup destination. Also check whether your Railway plan includes Postgres backups, and turn them on if it does.

## 7. Moving your existing data (optional)

To bring your local database's shops and orders to Railway:

```
docker compose exec -T db pg_dump -U market --no-owner --no-privileges market > local.sql
psql "<Railway database public URL>" < local.sql
```

Do this into the **empty** Railway database before the bot first starts there, then deploy.

## Changing the database later (developers)

Change the models in `app/models.py`, then create a migration against a database that is up to date:

```
alembic revision --autogenerate -m "what changed"
```

Read the generated file in `app/migrations/versions/` before committing. `tests/test_migrations.py` fails if the
models and migrations ever disagree.
