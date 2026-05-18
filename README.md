# CS2 Portfolio Tracker

A finance-style dashboard for Counter-Strike 2 skin inventories with a built-in
investment screener. Log in with Steam, get a portfolio view (total value, P&L,
historical chart), and surface undervalued skins worth buying.

Think "Robinhood for CS2 skins, with a stock screener built in."

## Stack

| Layer    | Tech                                         |
|----------|----------------------------------------------|
| Frontend | Next.js 14 (App Router), Tailwind, Recharts  |
| Backend  | FastAPI (async Python), APScheduler          |
| Database | Supabase (Postgres)                          |
| Auth     | Steam OpenID (no passwords) → JWT session    |

## Status

- ✅ Steam OpenID login
- ✅ Inventory fetch + cache
- ✅ Daily portfolio snapshots (cron)
- ✅ Cost basis entry, sortable inventory, per-item P&L
- ✅ Historical price caching + market screener (`/invest`)
- ⏳ Discord price alerts, multi-user polish, monetization

See `CLAUDE.md` for the full roadmap and architectural notes.

## Getting started

### Prerequisites
- Python 3.11+
- Node.js 18+
- A free [Supabase](https://supabase.com) project
- A Steam API key — https://steamcommunity.com/dev/apikey

### 1. Set up Supabase

Create a new Supabase project, then run both migrations in the SQL editor
in numerical order:

1. `supabase/migrations/001_initial_schema.sql` — users, inventory_items,
   portfolio_snapshots, price_alerts (with RLS enabled)
2. `backend/migrations/002_item_price_history.sql` — shared price history
   cache (with RLS enabled)

The frontend never queries Supabase directly — all access goes through the
FastAPI backend with the `service_role` key, which bypasses RLS. Leaking
the publishable key from the browser exposes nothing.

Grab these from Project Settings → API:
- **Project URL** → `SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_URL`
- **service_role key** → `SUPABASE_SERVICE_KEY` (backend only — never ship to browser)
- **publishable (anon) key** → `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_DEFAULT_KEY`

### 2. Backend

```bash
cd backend
python -m venv ../.venv
source ../.venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Fill in `.env`:
- `SUPABASE_URL`, `SUPABASE_SERVICE_KEY` — from above
- `STEAM_API_KEY` — from https://steamcommunity.com/dev/apikey
- `STEAM_SESSION_COOKIE` — required for price-history fetches; see the
  inline instructions in `.env.example` for how to copy `steamLoginSecure`
  from your browser cookies
- `JWT_SECRET` — generate one with `openssl rand -hex 32`

Run the API:

```bash
uvicorn backend.main:app --reload
# http://localhost:8000   (health: /health)
```

### 3. Frontend

```bash
cd frontend
npm install
cp .env.local.example .env.local
npm run dev
# http://localhost:3000
```

Fill in `.env.local` with `NEXT_PUBLIC_SUPABASE_URL`,
`NEXT_PUBLIC_SUPABASE_PUBLISHABLE_DEFAULT_KEY`, and leave
`NEXT_PUBLIC_API_URL` as `http://localhost:8000` for local dev.

## Project layout

```
backend/
  main.py                 # FastAPI app + APScheduler lifespan
  routers/                # auth, inventory, snapshots, history, signals
  services/               # steam, pricing, history, analysis
  tasks/snapshots.py      # daily portfolio snapshot job
  migrations/             # Supabase SQL migrations

frontend/
  app/
    dashboard/            # portfolio view
    invest/               # market screener
    auth/callback/        # Steam OpenID return
  components/
```

## Data sources

- **Inventory** — `steamcommunity.com/inventory/{steamid}/730/2` (free, unauthed)
- **Current prices** — CSGOTrader daily price JSON
- **Historical prices** — Steam `/market/pricehistory` (needs session cookie),
  cached in `item_price_history` with a 7-day refresh window

## Notes

- `item_price_history` is global/shared — never scoped to a user.
- Steam endpoints rate-limit aggressively. The screener seeds history in waves
  (top 100 → top 200 by price) rather than fetching everything at once.
- Signals are informational only, not financial advice. Prices can swing on
  game updates and case releases that no model predicts.

## Known limitations

This is a personal-use project that was made public for transparency, not
a production-hardened product. Notable rough edges:

- **Next.js 14.x residual CVEs.** Pinned at 14.2.35 to clear the criticals,
  but several lower-severity issues (DoS, cache poisoning, SSRF in image
  optimization) require a Next 15 or 16 major upgrade. The affected features
  aren't used here, but a fork running this in production should plan the
  upgrade.
- **`python-jose` is effectively unmaintained.** Migrating JWT signing to
  [PyJWT](https://github.com/jpadilla/pyjwt) is a future task. Today the
  app signs with HS256/HMAC, which keeps it clear of the known
  `python-jose` ASN.1/RSA CVEs, but the dependency itself is stale.
- **JWT leaks via Referer / browser history.** The Steam OpenID callback
  redirects to the frontend with the session token in a URL query string
  (`backend/routers/auth.py:78`). The right fix is a short-lived exchange
  code redeemed for an httpOnly cookie. Not exploited in personal use, but
  worth knowing before deploying multi-user.
- **Single-user in practice.** The schema is multi-tenant and `user_id`
  is threaded through the backend, but no onboarding, billing, or rate
  limiting exists yet. Don't expose this to untrusted users as-is.

More architectural detail, conventions, and gotchas live in `CLAUDE.md`.
