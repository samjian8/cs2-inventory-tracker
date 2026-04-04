"""
Investment signals / screener router.

GET /signals/screener
  Returns top N items by signal score across the entire CS2 market.
  On first call (or when coverage is thin), seeds history for the top 500
  items by current price using CSGOTrader data as the master item list.
  Subsequent calls return from the cached item_price_history table.

GET /signals/item/{market_hash_name}
  Returns the signal for a single item (used for per-item detail views).

Seeding strategy (from CLAUDE.md):
  1. Fetch CSGOTrader steam.json for current prices + item names.
  2. Sort by price descending, take top SEED_COUNT.
  3. Fire a background task to gradually fetch Steam history for each.
  4. Already-cached items are skipped (7-day freshness window).
"""
import asyncio
import logging
import time
from typing import Optional
from urllib.parse import unquote

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

from ..database import get_supabase
from ..deps import get_current_user
from ..services import history as history_service
from ..services import pricing as pricing_service
from ..services.analysis import ItemSignal, compute_signal, compute_signals_bulk

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/signals", tags=["signals"])

SEED_WAVE_1 = 100         # seed these on first screener load (fast, ~2.5 min)
SEED_WAVE_2 = 500         # expand to this in a background second pass
SCREENER_LIMIT_MAX = 200  # maximum items the screener will return
_seeding_in_progress = False
_seeded_count = 0         # tracks progress for the status endpoint



class SignalResponse(BaseModel):
    market_hash_name: str
    current_price_usd: float
    signal_score: float
    vs_30d_pct: Optional[float]
    vs_60d_pct: Optional[float]
    vs_90d_pct: Optional[float]
    avg_30d_usd: Optional[float]
    avg_60d_usd: Optional[float]
    avg_90d_usd: Optional[float]
    yr_position: Optional[float]
    yr_high_usd: Optional[float]
    yr_low_usd: Optional[float]
    trend_14d_pct_per_day: Optional[float]
    data_points: int
    days_since_last_trade: Optional[int]


def _signal_to_response(sig: ItemSignal) -> SignalResponse:
    return SignalResponse(**sig.__dict__)


# Screener result cache — avoids re-running 150+ DB queries + signal computation
# on every request. Signals only change meaningfully once daily, so 1 hour is fine.
_SCREENER_CACHE_TTL = 3600  # 1 hour
_screener_cache: list[SignalResponse] = []
_screener_cached_at: float = 0.0


def _read_history_for_one(name: str) -> list[dict]:
    """Read last 365 rows of cached history for a single item."""
    db = get_supabase()
    result = (
        db.table("item_price_history")
        .select("market_hash_name, price_date, price_usd, volume")
        .eq("market_hash_name", name)
        .order("price_date", desc=True)
        .limit(365)
        .execute()
    )
    rows = result.data or []
    if rows:
        rows.reverse()
    return rows




async def _seed_top_items(top_names: list[str]) -> None:
    global _seeding_in_progress, _seeded_count
    _seeding_in_progress = True
    logger.info("=== Seed task started: %d items ===", len(top_names))
    try:
        for i, name in enumerate(top_names):
            if history_service._is_stale(name):
                logger.info("[%d/%d] Fetching %r", i + 1, len(top_names), name)
                try:
                    rows = await history_service._fetch_from_steam(name)
                    if rows:
                        history_service._upsert_rows(rows)
                        logger.info("[%d/%d] Seeded %r (%d rows)", i + 1, len(top_names), name, len(rows))
                    else:
                        logger.warning("[%d/%d] No rows returned for %r", i + 1, len(top_names), name)
                    _seeded_count += 1
                    await asyncio.sleep(1.5)
                except Exception as exc:
                    logger.warning("[%d/%d] Seed failed for %r: %s", i + 1, len(top_names), name, exc)
                    await asyncio.sleep(1.5)
            else:
                logger.info("[%d/%d] Skipping %r (cached)", i + 1, len(top_names), name)
                _seeded_count += 1
    finally:
        _seeding_in_progress = False
        logger.info("=== Seed task finished: %d seeded ===", _seeded_count)


class ScreenerStatus(BaseModel):
    seeded_count: int
    seeding_in_progress: bool
    wave1_target: int
    wave2_target: int


@router.get("/screener/status", response_model=ScreenerStatus)
async def screener_status(_current_user: dict = Depends(get_current_user)):
    """Return how many items have been seeded and whether seeding is running."""
    return ScreenerStatus(
        seeded_count=_seeded_count,
        seeding_in_progress=_seeding_in_progress,
        wave1_target=SEED_WAVE_1,
        wave2_target=SEED_WAVE_2,
    )


@router.get("/screener", response_model=list[SignalResponse])
async def screener(
    limit: int = Query(default=50, ge=1, le=SCREENER_LIMIT_MAX),
    min_price_usd: float = Query(default=1.0, ge=0),
    force: bool = Query(default=False),
    _current_user: dict = Depends(get_current_user),
):
    """
    Return the top `limit` items ranked by signal score across the CS2 market.

    On first call the endpoint seeds history for the top 500 most valuable items
    in the background. Items with cached data are scored immediately. Results
    improve as the background seed job completes.

    - min_price_usd: filter out items below this price (default $1)
    - limit: how many results to return (max 200)
    - force: bypass the server-side cache and recompute
    """
    global _screener_cache, _screener_cached_at

    # 1. Load current prices from CSGOTrader (1-hour in-memory cache)
    prices = await pricing_service.get_prices()

    # 2. Build ranked list of items in the tradeable price range
    SEED_MAX_PRICE = 500.0
    ranked = sorted(
        (
            (name, p)
            for name in prices
            if (p := pricing_service.extract_price(prices, name)) is not None
            and p <= SEED_MAX_PRICE
        ),
        key=lambda x: x[1],
        reverse=True,
    )[:SEED_WAVE_2]

    # 3. If seeding hasn't started, kick it off in the background
    if not _seeding_in_progress and ranked:
        top_names = [name for name, _ in ranked]
        logger.info("Kicking off background seed for %d items", len(top_names))
        asyncio.create_task(_seed_top_items(top_names))

    # 4. Return from cache if fresh and not a forced refresh
    cache_age = time.monotonic() - _screener_cached_at
    if not force and _screener_cache and cache_age < _SCREENER_CACHE_TTL:
        logger.debug("Screener cache hit (age %.0fs)", cache_age)
        filtered = [r for r in _screener_cache if r.current_price_usd >= min_price_usd]
        return filtered[:limit]

    # 5. Cache miss — read history + compute signals for all ranked items.
    #    We check more than SEED_WAVE_2 entries (some won't have enough data),
    #    and cache the full scored list so any limit/min_price combo is served cheaply.
    items_input = []
    for name, price in ranked:
        rows = _read_history_for_one(name)
        if len(rows) >= 14:
            items_input.append((name, rows, price))

    signals = compute_signals_bulk(items_input)
    _screener_cache = [_signal_to_response(sig) for sig in signals]
    _screener_cached_at = time.monotonic()
    logger.info("Screener cache populated: %d items scored", len(_screener_cache))

    filtered = [r for r in _screener_cache if r.current_price_usd >= min_price_usd]
    return filtered[:limit]


@router.get("/item/{market_hash_name:path}", response_model=SignalResponse)
async def item_signal(
    market_hash_name: str,
    _current_user: dict = Depends(get_current_user),
):
    """
    Return the investment signal for a single item.
    Fetches/caches history if needed (may be slow on first call).
    """
    name = unquote(market_hash_name)
    if not name:
        raise HTTPException(status_code=400, detail="market_hash_name is required.")

    prices = await pricing_service.get_prices()
    current_price = pricing_service.extract_price(prices, name)

    history_rows = await history_service.get_price_history(name)
    if not history_rows:
        raise HTTPException(status_code=404, detail=f"No price history for {name!r}.")

    signal = compute_signal(name, history_rows, current_price)
    if signal is None:
        raise HTTPException(
            status_code=422,
            detail=f"Insufficient price history for {name!r} (need ≥14 data points).",
        )

    return _signal_to_response(signal)
