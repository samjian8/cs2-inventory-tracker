"""
CSGOTrader price data service.

Prices update daily so we cache the full JSON for 1 hour in memory.
Price lookup is O(1) by market_hash_name.
"""
import time
from typing import Optional

import httpx

CSGOTRADER_URL = "https://prices.csgotrader.app/latest/steam.json"
_CACHE_TTL = 3600  # 1 hour

_cache_data: dict = {}
_cache_fetched_at: float = 0.0


async def _fetch_prices() -> dict:
    async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
        resp = await client.get(CSGOTRADER_URL)
        resp.raise_for_status()
        return resp.json()


async def get_prices() -> dict:
    """Return the full CSGOTrader price dict, refreshing if stale."""
    global _cache_data, _cache_fetched_at

    if _cache_data and (time.monotonic() - _cache_fetched_at) < _CACHE_TTL:
        return _cache_data

    _cache_data = await _fetch_prices()
    _cache_fetched_at = time.monotonic()
    return _cache_data


def extract_price(prices: dict, market_hash_name: str) -> Optional[float]:
    """
    Pull the best available USD price for an item.
    Prefers last_24h, falls back to longer windows.
    Returns None if not found.
    """
    entry = prices.get(market_hash_name)
    if not entry:
        return None

    for key in ("last_24h", "last_7d", "last_30d", "last_90d"):
        val = entry.get(key)
        if val and float(val) > 0:
            return float(val)

    return None
