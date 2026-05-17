-- Migration 002: item_price_history table
-- Run this in the Supabase SQL editor.
-- item_price_history is shared across all users — never scoped to user_id.

CREATE TABLE IF NOT EXISTS item_price_history (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    market_hash_name text NOT NULL,
    price_date  date NOT NULL,
    price_usd   numeric NOT NULL,
    volume      int,
    fetched_at  timestamptz DEFAULT now(),
    UNIQUE (market_hash_name, price_date)
);

-- Index for fast per-item lookups (the common query pattern)
CREATE INDEX IF NOT EXISTS idx_iph_name_date
    ON item_price_history (market_hash_name, price_date DESC);

-- Index for finding stale items (fetched_at < now() - interval '7 days')
CREATE INDEX IF NOT EXISTS idx_iph_fetched_at
    ON item_price_history (market_hash_name, fetched_at DESC);

-- Cleanup: purge entries older than 1 year to stay within Supabase free tier.
-- Run periodically (e.g. monthly) or add a pg_cron job:
--   SELECT cron.schedule('cleanup-old-price-history', '0 3 1 * *',
--     $$DELETE FROM item_price_history WHERE price_date < now() - interval '1 year'$$);

-- Row Level Security — only the service_role (backend) reads/writes this table.
ALTER TABLE item_price_history ENABLE ROW LEVEL SECURITY;
