"""
Historical price data service.

Fetches from the Steam market price history endpoint and caches results
in the item_price_history Supabase table. Re-fetches only when the most
recent entry for a given item is older than STALE_DAYS days.

Schema (after migration):
  item_price_history:
    market_hash_name text, price_date date, price_usd numeric, volume int
    PRIMARY KEY (market_hash_name, price_date)   -- no id UUID, no fetched_at

  item_price_cache_meta:
    market_hash_name text PRIMARY KEY, last_fetched_at timestamptz
    -- staleness tracking lives here, one row per item

Steam endpoint (free, no key):
  https://steamcommunity.com/market/pricehistory/?appid=730&market_hash_name={name}

Response shape:
  {"success": true, "prices": [["Jan 01 2024 01: +0", "10.00", "100"], ...]}
"""
import asyncio
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Optional
from urllib.parse import quote, unquote

import httpx

from ..config import settings
from ..database import get_supabase

logger = logging.getLogger(__name__)

STEAM_HISTORY_URL = (
    "https://steamcommunity.com/market/pricehistory/"
    "?country=US&currency=1&appid=730&market_hash_name={name}"
)
STALE_DAYS = 7
# Throttle concurrent Steam requests — rate limits are aggressive
_STEAM_SEMAPHORE = asyncio.Semaphore(2)


def _parse_steam_date(date_str: str) -> Optional[date]:
    """Parse Steam's date format: 'Jan 01 2024 01: +0'"""
    try:
        parts = date_str.split()  # ["Jan", "01", "2024", ...]
        return datetime.strptime(f"{parts[0]} {parts[1]} {parts[2]}", "%b %d %Y").date()
    except (ValueError, IndexError):
        logger.warning("Could not parse Steam date: %r", date_str)
        return None


async def _fetch_from_steam(market_hash_name: str) -> list[dict]:
    """Hit the Steam price history endpoint. Returns list of row dicts."""
    encoded = quote(market_hash_name, safe="")
    url = STEAM_HISTORY_URL.format(name=encoded)

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Referer": "https://steamcommunity.com/market/",
    }
    cookies = {}
    if settings.steam_session_cookie:
        # DevTools shows the value URL-encoded; pass the decoded form to httpx
        cookies["steamLoginSecure"] = unquote(settings.steam_session_cookie)

    async with _STEAM_SEMAPHORE:
        async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
            resp = await client.get(url, headers=headers, cookies=cookies)
            resp.raise_for_status()
            data = resp.json()

    if not data.get("success") or not data.get("prices"):
        return []

    rows = []
    seen_dates: set[date] = set()
    for entry in data["prices"]:
        if len(entry) < 3:
            continue
        price_date = _parse_steam_date(entry[0])
        if price_date is None or price_date in seen_dates:
            continue
        seen_dates.add(price_date)
        try:
            rows.append(
                {
                    "market_hash_name": market_hash_name,
                    "price_date": price_date.isoformat(),
                    "price_usd": float(entry[1]),
                    "volume": int(entry[2]) if entry[2] else None,
                }
            )
        except (ValueError, TypeError):
            continue

    return rows


def _is_stale(market_hash_name: str) -> bool:
    """Return True if the item has no cache entry or its last fetch is old."""
    db = get_supabase()
    result = (
        db.table("item_price_cache_meta")
        .select("last_fetched_at")
        .eq("market_hash_name", market_hash_name)
        .limit(1)
        .execute()
    )
    if not result.data:
        return True
    try:
        fetched_at = datetime.fromisoformat(
            result.data[0]["last_fetched_at"].replace("Z", "+00:00")
        )
    except (ValueError, KeyError):
        return True
    return fetched_at < datetime.now(timezone.utc) - timedelta(days=STALE_DAYS)


def _update_meta(market_hash_name: str) -> None:
    """Upsert a single row into item_price_cache_meta to mark the item as freshly fetched."""
    db = get_supabase()
    db.table("item_price_cache_meta").upsert(
        {
            "market_hash_name": market_hash_name,
            "last_fetched_at": datetime.now(timezone.utc).isoformat(),
        },
        on_conflict="market_hash_name",
    ).execute()


def _read_cached(market_hash_name: str) -> list[dict]:
    """Return cached rows for an item (up to 1 year), ordered by date ascending."""
    db = get_supabase()
    result = (
        db.table("item_price_history")
        .select("price_date, price_usd, volume")
        .eq("market_hash_name", market_hash_name)
        .order("price_date", desc=True)
        .limit(365)
        .execute()
    )
    rows = result.data or []
    rows.reverse()
    return rows


def _upsert_rows(rows: list[dict]) -> None:
    if not rows:
        return
    db = get_supabase()
    CHUNK = 500
    for i in range(0, len(rows), CHUNK):
        db.table("item_price_history").upsert(
            rows[i : i + CHUNK],
            on_conflict="market_hash_name,price_date",
        ).execute()
    # Mark the item as freshly fetched in the metadata table
    if rows:
        _update_meta(rows[0]["market_hash_name"])


def _get_fresh_names(names: list[str]) -> set[str]:
    """Return the subset of names whose cache is still fresh (fetched within STALE_DAYS)."""
    if not names:
        return set()
    db = get_supabase()
    cutoff = (datetime.now(timezone.utc) - timedelta(days=STALE_DAYS)).isoformat()
    result = (
        db.table("item_price_cache_meta")
        .select("market_hash_name")
        .in_("market_hash_name", names)
        .gte("last_fetched_at", cutoff)
        .execute()
    )
    return {row["market_hash_name"] for row in (result.data or [])}


async def get_price_history(market_hash_name: str) -> list[dict]:
    """
    Return price history for one item.
    Fetches from Steam and caches in Supabase if stale; otherwise returns cache.
    Each row: {price_date: str, price_usd: float, volume: int|None}
    """
    if await asyncio.to_thread(_is_stale, market_hash_name):
        logger.info("Fetching Steam history for %r", market_hash_name)
        try:
            rows = await _fetch_from_steam(market_hash_name)
            if rows:
                await asyncio.to_thread(_upsert_rows, rows)
        except httpx.HTTPStatusError as exc:
            logger.warning(
                "Steam history fetch failed for %r: HTTP %s",
                market_hash_name,
                exc.response.status_code,
            )
        except httpx.RequestError as exc:
            logger.warning("Steam history connection error for %r: %s", market_hash_name, exc)

    return await asyncio.to_thread(_read_cached, market_hash_name)


def read_cached_bulk(market_hash_names: list[str]) -> dict[str, list[dict]]:
    """
    Fetch cached history for multiple items in a single DB query.
    Returns a dict mapping market_hash_name -> list of rows (ascending date).
    Items with no data are omitted from the result.
    """
    if not market_hash_names:
        return {}
    db = get_supabase()
    cutoff = (datetime.now(timezone.utc).date() - timedelta(days=365)).isoformat()
    result = (
        db.table("item_price_history")
        .select("market_hash_name, price_date, price_usd, volume")
        .in_("market_hash_name", market_hash_names)
        .gte("price_date", cutoff)
        .order("price_date", desc=False)
        .execute()
    )
    rows = result.data or []
    grouped: dict[str, list[dict]] = {}
    for row in rows:
        name = row["market_hash_name"]
        grouped.setdefault(name, []).append(
            {"price_date": row["price_date"], "price_usd": row["price_usd"], "volume": row["volume"]}
        )
    return grouped


async def seed_history_for_names(names: list[str], delay_seconds: float = 1.5) -> None:
    """
    Background task: fetch + cache history for a list of names in sequence.
    Introduces a delay between requests to respect Steam rate limits.
    Only fetches items that are actually stale.
    """
    fresh = await asyncio.to_thread(_get_fresh_names, names)
    for name in names:
        if name not in fresh:
            try:
                rows = await _fetch_from_steam(name)
                if rows:
                    await asyncio.to_thread(_upsert_rows, rows)
                    logger.info("Seeded history for %r (%d rows)", name, len(rows))
                await asyncio.sleep(delay_seconds)
            except Exception as exc:
                logger.warning("Seed failed for %r: %s", name, exc)
                await asyncio.sleep(delay_seconds)
