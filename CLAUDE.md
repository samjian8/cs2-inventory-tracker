# CS2 Portfolio Tracker — CLAUDE.md

## Project Overview
A personal finance-style dashboard for CS2 (Counter-Strike 2) skin inventories.
Users connect their Steam account and get a clean portfolio view: total value,
per-item P&L, historical value charts, and price alerts.

Think: "Robinhood for CS2 skins."

---

## Tech Stack

| Layer      | Technology              | Notes                                      |
|------------|-------------------------|--------------------------------------------|
| Frontend   | Next.js 14 (App Router) | Deployed on Vercel                         |
| Backend    | FastAPI (Python)        | Deployed on Railway or Render              |
| Database   | Supabase (Postgres)     | Managed, free tier, built-in auth helpers  |
| Auth       | Steam OpenID            | Users log in with Steam — no passwords     |
| Styling    | Tailwind CSS + shadcn/ui| Clean, dark-mode-first UI                  |
| Charts     | Recharts                | Portfolio value over time                  |

---

## Project Structure

```
cs2-tracker/
├── frontend/                  # Next.js app
│   ├── app/
│   │   ├── page.tsx           # Landing page
│   │   ├── dashboard/         # Main portfolio view
│   │   └── api/               # Next.js API routes (lightweight proxies only)
│   └── components/
│       ├── PortfolioChart.tsx
│       ├── InventoryTable.tsx
│       └── ItemCard.tsx
│
└── backend/                   # FastAPI app
    ├── main.py
    ├── routers/
    │   ├── auth.py            # Steam OpenID login flow
    │   ├── inventory.py       # Fetch + cache Steam inventory
    │   ├── prices.py          # Price data aggregation
    │   └── alerts.py          # Price alert CRUD
    ├── models/                # SQLAlchemy models
    ├── services/
    │   ├── steam.py           # Steam API client
    │   └── pricing.py         # Price source abstraction
    └── tasks/                 # Cron jobs (price snapshots)
```

---

## Key APIs & Data Sources

### Steam APIs (free, no key needed for inventory)
- Inventory: `https://steamcommunity.com/inventory/{steamid}/730/2`
- Item details come back with `market_hash_name` — use this as the canonical item identifier
- Steam login: use `python-openid` or `steam` Python package for OpenID flow

### Price Data
- **Primary:** Steam Community Market price endpoint (rate-limited, use carefully)
  - `https://steamcommunity.com/market/priceoverview/?appid=730&market_hash_name={name}`
- **Better:** CSGOTrader price JSON (community-maintained, updated daily)
  - `https://prices.csgotrader.app/latest/prices.json`
- **Aggregated (best):** PriceEmpire API — aggregates Buff163, Skinport, Steam, CS.deals
  - Has a free tier, returns prices across multiple markets

### Float / Pattern Data
- CSFloat API: `https://api.csfloat.com/` — returns float value and paint seed for inspect links
- Only needed for premium features, skip for MVP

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

-- Cached inventory snapshots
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

---

## Core Workflows

### 1. Steam Login Flow
1. User clicks "Login with Steam" on landing page
2. Frontend redirects to FastAPI `/auth/steam/login`
3. FastAPI redirects to Steam OpenID endpoint
4. Steam redirects back to `/auth/steam/callback` with verified Steam ID
5. Backend creates/updates user in Supabase, returns JWT session token
6. Frontend stores token, redirects to `/dashboard`

### 2. Inventory Sync
1. On dashboard load, call `GET /inventory/sync`
2. Backend fetches Steam inventory for the user's Steam ID
3. Parse items, look up current prices from CSGOTrader/PriceEmpire
4. Upsert items into `inventory_items` table
5. Return enriched inventory (item + current price + P&L if cost basis exists)

### 3. Daily Snapshot Cron Job
- Runs once daily (use APScheduler in FastAPI or a Railway cron)
- For each active user, fetch current portfolio value
- Insert row into `portfolio_snapshots`
- This powers the historical chart

### 4. Price Alerts
- On each inventory sync, check open alerts against current prices
- If triggered, mark alert as triggered and send notification (email via Resend.com, or just in-app for MVP)

---

## Development Phases

### Phase 1 — MVP (build this first)
- [ ] Steam OpenID login
- [ ] Inventory fetch + display
- [ ] Real-time portfolio total value
- [ ] Per-item current price display
- [ ] Basic dark-mode dashboard UI

### Phase 2 — Portfolio Features
- [ ] Historical value chart (30/90/all-time)
- [ ] Cost basis input per item (manual)
- [ ] P&L per item (unrealized gains/losses)
- [ ] Portfolio breakdown by category (rifles, knives, cases, etc.)

### Phase 3 — Monetization Layer
- [ ] Price alerts (free: 3, paid: unlimited)
- [ ] Stripe subscription integration
- [ ] Affiliate links to Skinport/CS.deals on item cards

---

## Code Style & Conventions

### Python (FastAPI backend)
- Use `async/await` throughout — FastAPI is async-first
- Pydantic models for all request/response schemas
- Keep routers thin — business logic goes in `services/`
- Use `httpx` (async) for external API calls, not `requests`
- Environment variables via `python-dotenv` + `pydantic-settings`
- Format with `black`, lint with `ruff`

### TypeScript (Next.js frontend)
- Use App Router, not Pages Router
- Fetch data in Server Components where possible (better performance)
- Client Components only when interactivity is needed
- Use `shadcn/ui` for base components — don't build from scratch
- Dark mode default — the CS2 audience expects dark UI

### General
- Never hardcode API keys — always use environment variables
- Keep external API calls in dedicated service files, not inline in routes
- Add loading states and error boundaries — inventory sync can be slow

---

## Environment Variables

```bash
# Backend (.env)
SUPABASE_URL=
SUPABASE_SERVICE_KEY=
STEAM_API_KEY=           # Get from https://steamcommunity.com/dev/apikey
PRICE_EMPIRE_API_KEY=    # Optional, for premium price data
JWT_SECRET=
FRONTEND_URL=http://localhost:3000

# Frontend (.env.local)
NEXT_PUBLIC_SUPABASE_URL=
NEXT_PUBLIC_SUPABASE_ANON_KEY=
NEXT_PUBLIC_API_URL=http://localhost:8000
```

---

## Gotchas & Known Issues

- **Steam rate limits:** The Steam inventory endpoint is rate-limited. Cache inventory
  aggressively (don't re-fetch more than once per 10 minutes per user).
- **Private inventories:** Some Steam users set their inventory to private.
  Handle the 403 gracefully with a clear UI message.
- **market_hash_name encoding:** Item names with special characters (★, |, spaces)
  need URL encoding when hitting the Steam price endpoint.
- **Price data lag:** CSGOTrader prices update daily, not real-time. Make this
  clear in the UI so users don't expect tick-by-tick accuracy.
- **Steam ID formats:** Steam has multiple ID formats (SteamID32, SteamID64).
  Always store and use SteamID64 (17-digit number) internally.
- **Supabase free tier limits:** 500MB database, 2GB bandwidth. More than enough
  for MVP. Snapshot data will grow — add a cleanup job later to keep only
  90 days of snapshots per user on the free tier.
```
