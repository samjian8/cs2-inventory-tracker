# CS2 Portfolio Tracker — CLAUDE.md

## Project Overview
A finance-style dashboard for CS2 (Counter-Strike 2) skin inventories and market
investment analysis. Users connect their Steam account and get a portfolio view
(total value, per-item P&L, historical charts) plus investment signals to identify
undervalued skins worth buying.

Think: "Robinhood for CS2 skins, with a stock screener built in."

Currently in personal-use mode (single active user) but architected for multiple
users from day one. Never hardcode Steam IDs or user-specific values — always
parameterize by user_id from the authenticated session.

---

## Tech Stack

| Layer      | Technology              | Notes                                      |
|------------|-------------------------|--------------------------------------------|
| Frontend   | Next.js 14 (App Router) | Deployed on Vercel                         |
| Backend    | FastAPI (Python)        | Deployed on Railway or Render              |
| Database   | Supabase (Postgres)     | Managed, free tier, built-in auth helpers  |
| Auth       | Steam OpenID            | Users log in with Steam — no passwords     |
| Styling    | Tailwind CSS + shadcn/ui| Dark-mode-first UI                         |
| Charts     | Recharts                | Portfolio value + price history            |

---

## Project Structure

```
cs2-tracker/
├── frontend/                  # Next.js app
│   ├── app/
│   │   ├── page.tsx           # Landing page (future — skip for now)
│   │   ├── dashboard/         # Main portfolio view
│   │   ├── invest/            # Investment analysis / market signals
│   │   └── api/               # Next.js API routes (lightweight proxies only)
│   └── components/
│       ├── PortfolioChart.tsx
│       ├── InventoryTable.tsx
│       ├── ItemCard.tsx
│       └── SignalCard.tsx      # Investment signal display
│
└── backend/                   # FastAPI app
    ├── main.py
    ├── routers/
    │   ├── auth.py            # Steam OpenID login flow ✅
    │   ├── inventory.py       # Fetch + cache Steam inventory ✅
    │   ├── prices.py          # Price data aggregation
    │   ├── history.py         # Historical price data + caching
    │   ├── signals.py         # Investment signal generation
    │   └── alerts.py          # Price alert CRUD
    ├── models/                # SQLAlchemy models
    ├── services/
    │   ├── steam.py           # Steam API client ✅
    │   ├── pricing.py         # Current price source abstraction
    │   └── analysis.py        # Signal calculation logic
    └── tasks/                 # Cron jobs
        └── snapshots.py       # Daily portfolio snapshots ✅
```

---

## Key APIs & Data Sources

### Steam APIs (free, no key needed for inventory)
- Inventory: `https://steamcommunity.com/inventory/{steamid}/730/2`
- Item details come back with `market_hash_name` — canonical item identifier
- Steam login: use `python-openid` or `steam` Python package for OpenID flow

### Current Price Data
- **Primary:** CSGOTrader price JSON (community-maintained, updated daily, free)
  - `https://prices.csgotrader.app/latest/prices.json`
- **Aggregated:** PriceEmpire API — aggregates Buff163, Skinport, Steam, CS.deals
  - Free tier available, returns prices across multiple markets

### Historical Price Data (key for investment analysis)
- **Steam price history endpoint (free, no key needed):**
  - `https://steamcommunity.com/market/pricehistory/?appid=730&market_hash_name={name}`
  - Returns up to 1 year of daily price + volume data
  - Rate-limited — fetch once and cache in Supabase, refresh weekly
- **Steamwebapi.com** — free key, clean history endpoint, Python package available
- **PriceEmpire** — historical data also available on free tier

### Float / Pattern Data
- CSFloat API: `https://api.csfloat.com/` — float value and paint seed
- Future feature only, skip for now

---

## Database Schema (Supabase / Postgres)

```sql
-- Users (created on first Steam login)
users (
  id uuid PRIMARY KEY,
  steam_id text UNIQUE NOT NULL,
  steam_display_name text,
  avatar_url text,
  created_at timestamptz DEFAULT now()
)

-- Cached inventory items
inventory_items (
  id uuid PRIMARY KEY,
  user_id uuid REFERENCES users(id),
  asset_id text NOT NULL,              -- Steam asset ID (unique per item instance)
  market_hash_name text NOT NULL,       -- e.g. "AK-47 | Redline (Field-Tested)"
  icon_url text,
  cost_basis_usd numeric,              -- What user paid (manually entered, optional)
  acquired_at timestamptz,
  last_seen_at timestamptz DEFAULT now()
)

-- Daily portfolio value snapshots (for the chart)
portfolio_snapshots (
  id uuid PRIMARY KEY,
  user_id uuid REFERENCES users(id),
  snapshot_date date NOT NULL,
  total_value_usd numeric NOT NULL,
  item_count int
)

-- Cached historical price data per item (shared across users, not scoped to user_id)
item_price_history (
  id uuid PRIMARY KEY,
  market_hash_name text NOT NULL,
  price_date date NOT NULL,
  price_usd numeric NOT NULL,
  volume int,
  fetched_at timestamptz DEFAULT now(),
  UNIQUE(market_hash_name, price_date)
)

-- Price alerts
price_alerts (
  id uuid PRIMARY KEY,
  user_id uuid REFERENCES users(id),
  market_hash_name text NOT NULL,
  target_price_usd numeric NOT NULL,
  direction text CHECK (direction IN ('above', 'below')),
  triggered_at timestamptz,
  is_active boolean DEFAULT true
)
```

Note: `item_price_history` is shared across all users — no need to fetch the
same skin's history multiple times. Fetch once, cache for everyone.

---

## Core Workflows

### 1. Steam Login Flow ✅
1. User clicks "Login with Steam"
2. Frontend redirects to FastAPI `/auth/steam/login`
3. FastAPI redirects to Steam OpenID endpoint
4. Steam redirects back to `/auth/steam/callback` with verified Steam ID
5. Backend creates/updates user in Supabase, returns JWT session token
6. Frontend stores token, redirects to `/dashboard`

### 2. Inventory Sync ✅
1. On dashboard load, call `GET /inventory/sync`
2. Backend fetches Steam inventory for the authenticated user's Steam ID
3. Parse items, look up current prices from CSGOTrader/PriceEmpire
4. Upsert items into `inventory_items` table
5. Return enriched inventory (item + current price + P&L if cost basis exists)

### 3. Daily Snapshot Cron Job ✅
- Runs once daily via APScheduler
- For each active user, calculates and stores current portfolio value
- Inserts row into `portfolio_snapshots`
- Powers the historical portfolio chart

### 4. Historical Price Fetch (to build)
1. For a given `market_hash_name`, check `item_price_history` in Supabase
2. If data exists and was fetched within the last 7 days, return cached data
3. Otherwise, hit the Steam price history endpoint
4. Parse and upsert into `item_price_history`
5. Return full history array

### 5. Investment Signal Generation (to build)
For each item, calculate:
- Current price vs. 30/60/90-day average (% above or below)
- Position within 1-year range: (current - 1yr_low) / (1yr_high - 1yr_low)
- Price trend: slope of last 14 days (rising/falling/flat)
- Volume trend: is trading activity increasing or decreasing?
- Signal score: composite of above — higher score = more interesting buy opportunity

### 6. Screener Seeding Strategy (important)
The `/invest` screener shows signals across the entire CS2 market, not just owned
items. This means `item_price_history` needs to be pre-populated for a broad set
of skins — not just the ones in the user's inventory.

Do NOT try to fetch history for all 30,000+ CS2 items at once — this will hammer
rate limits immediately.

Instead, use a tiered seeding approach:
1. Use the CSGOTrader price JSON (`https://prices.csgotrader.app/latest/prices.json`)
   as the master item list — it contains every tradeable skin with current prices
2. On first screener load, seed history only for the top 500 items by current
   Steam market price (highest value skins first — these are what traders care about)
3. Add a background task that gradually expands coverage over time
4. Items in any user's inventory always get history fetched regardless of rank
5. Cache aggressively — 7 day refresh window per item

---

## Development Phases

### Phase 1 — Core (✅ complete)
- ✅ Steam OpenID login
- ✅ Inventory fetch + display
- ✅ Daily snapshot cron job

### Phase 2 — Dashboard (current focus)
- [ ] Portfolio total value + 24h change in dashboard header
- [ ] Historical portfolio chart (30/90/all-time toggle)
- [ ] Per-item current price display
- [ ] Cost basis input per item (manual)
- [ ] P&L per item (unrealized gains/losses, green/red)
- [ ] Portfolio breakdown by category (rifles, knives, cases, etc.)

### Phase 3 — Investment Analysis (next)
- [ ] Historical price fetch + Supabase caching (`item_price_history` table)
- [ ] Per-item price history chart (click any item to see its 1yr chart)
- [ ] Investment signals: current price vs. 30/60/90-day averages
- [ ] Investment signals: position within 1-year high/low range
- [ ] `/invest` page — market screener showing top signal scores across all skins
      (not just owned ones — show what's worth buying right now)
- [ ] Discord webhook for price alerts (no email needed for now)

### Phase 4 — Multi-user & Monetization (future, when ready)
- [ ] Landing page with "Login with Steam" CTA
- [ ] Stripe subscription (free: basic tracker, paid: investment signals)
- [ ] Affiliate links to Skinport/CS.deals on item cards
- [ ] Email notifications via Resend.com
- [ ] Polish error states and onboarding for new users

---

## Code Style & Conventions

### Python (FastAPI backend)
- Use `async/await` throughout — FastAPI is async-first
- Pydantic models for all request/response schemas
- Keep routers thin — business logic goes in `services/`
- Use `httpx` (async) for external API calls, not `requests`
- Environment variables via `python-dotenv` + `pydantic-settings`
- Format with `black`, lint with `ruff`
- **Always accept `user_id` as a parameter — never hardcode or assume a single user**

### TypeScript (Next.js frontend)
- Use App Router, not Pages Router
- Fetch data in Server Components where possible
- Client Components only when interactivity is needed
- Use `shadcn/ui` for base components — don't build from scratch
- Dark mode default throughout

### General
- Never hardcode API keys or user identifiers — always use environment variables
  and session context
- Keep external API calls in dedicated service files, not inline in routes
- Add loading states and error boundaries — inventory sync and history fetches
  can be slow
- `item_price_history` is global/shared — never scope it to a user_id

---

## Environment Variables

```bash
# Backend (.env)
SUPABASE_URL=
SUPABASE_SERVICE_KEY=
STEAM_API_KEY=               # https://steamcommunity.com/dev/apikey
PRICE_EMPIRE_API_KEY=        # Free tier at pricempire.com
STEAMWEBAPI_KEY=             # Free key at steamwebapi.com (for history endpoint)
JWT_SECRET=                  # openssl rand -hex 32
FRONTEND_URL=http://localhost:3000
DISCORD_WEBHOOK_URL=         # Optional, for price alert notifications

# Frontend (.env.local)
NEXT_PUBLIC_SUPABASE_URL=
NEXT_PUBLIC_SUPABASE_ANON_KEY=
NEXT_PUBLIC_API_URL=http://localhost:8000
```

---

## Gotchas & Known Issues

- **Steam rate limits:** The Steam inventory endpoint is rate-limited. Cache
  inventory aggressively (don't re-fetch more than once per 10 minutes per user).
- **Steam price history rate limits:** Hit this endpoint sparingly. Cache results
  in `item_price_history` and only re-fetch if data is older than 7 days.
- **Private inventories:** Some Steam users set their inventory to private.
  Handle the 403 gracefully with a clear UI message.
- **market_hash_name encoding:** Item names with special characters (★, |, spaces)
  need URL encoding when hitting Steam endpoints.
- **Price data lag:** CSGOTrader prices update daily, not real-time. Make this
  clear in the UI.
- **Steam ID formats:** Steam has multiple ID formats (SteamID32, SteamID64).
  Always store and use SteamID64 (17-digit number) internally.
- **Supabase free tier limits:** 500MB database, 2GB bandwidth. `item_price_history`
  will grow fast across many skins — add a cleanup job to purge entries older
  than 1 year.
- **Signal quality disclaimer:** Investment signals are based on historical price
  patterns only. CS2 skin prices can spike or crash due to game updates, case
  releases, and Valve decisions that no model can predict. Display a clear
  disclaimer in the UI that signals are informational, not financial advice.
