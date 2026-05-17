-- Enable UUID generation
create extension if not exists "pgcrypto";

-- Users — created/updated on Steam login
create table if not exists users (
  id uuid primary key default gen_random_uuid(),
  steam_id text unique not null,
  steam_display_name text,
  avatar_url text,
  created_at timestamptz default now()
);

-- Cached inventory items per user
create table if not exists inventory_items (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id) on delete cascade,
  asset_id text not null,
  market_hash_name text not null,
  icon_url text,
  cost_basis_usd numeric,
  acquired_at timestamptz,
  last_seen_at timestamptz default now(),
  unique (user_id, asset_id)
);

-- Daily portfolio value snapshots (drives the history chart)
create table if not exists portfolio_snapshots (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id) on delete cascade,
  snapshot_date date not null,
  total_value_usd numeric not null,
  item_count int,
  unique (user_id, snapshot_date)
);

-- Price alerts
create table if not exists price_alerts (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references users(id) on delete cascade,
  market_hash_name text not null,
  target_price_usd numeric not null,
  direction text not null check (direction in ('above', 'below')),
  triggered_at timestamptz,
  is_active boolean default true,
  created_at timestamptz default now()
);

-- Row Level Security
-- The frontend never queries Supabase tables directly — all data access goes
-- through the FastAPI backend, which uses the service_role key (bypasses RLS).
-- Enabling RLS with no policies denies access to the anon and authenticated
-- roles, so leaking the publishable key from the frontend exposes nothing.
alter table users               enable row level security;
alter table inventory_items     enable row level security;
alter table portfolio_snapshots enable row level security;
alter table price_alerts        enable row level security;
