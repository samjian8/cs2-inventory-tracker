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

## Local setup

### Prerequisites
- Python 3.11+
- Node.js 18+
- A Supabase project (free tier is fine)
- A Steam API key — https://steamcommunity.com/dev/apikey

### Backend

```bash
cd backend
python -m venv ../.venv
source ../.venv/bin/activate
pip install -r requirements.txt
cp .env.example .env       # then fill in the values
```

Run the SQL migrations in `backend/migrations/` against your Supabase project
(Supabase dashboard → SQL editor → paste + run, in numerical order).

Start the API:

```bash
uvicorn backend.main:app --reload
# http://localhost:8000  (health check: /health)
```

`STEAM_SESSION_COOKIE` is required for Steam price history fetches — see the
comments in `.env.example` for how to grab it from your browser cookies.

### Frontend

```bash
cd frontend
npm install
cp .env.local.example .env.local   # then fill in the values
npm run dev
# http://localhost:3000
```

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

More architectural detail, conventions, and gotchas live in `CLAUDE.md`.
