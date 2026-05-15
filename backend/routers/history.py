"""
Historical price data router.

GET /history/{market_hash_name}
  Returns cached price history for one item, fetching from Steam if stale.
  No auth required — data is public market info shared across all users.
"""
import logging
from typing import Optional
from urllib.parse import unquote

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..config import settings
from ..deps import get_current_user
from ..services import history as history_service
from ..services import pricing as pricing_service
from ..services.analysis import compute_signal

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/history", tags=["history"])


@router.get("/_debug")
async def debug_fetch(_current_user: dict = Depends(get_current_user)):
    """
    Diagnostic: fetch + upsert one known-good item end-to-end.
    Hit http://localhost:8000/history/_debug in a browser.
    """
    test_item = "AK-47 | Redline (Field-Tested)"
    cookie = settings.steam_session_cookie
    result = {
        "cookie_set": bool(cookie),
        "cookie_preview": cookie[:30] + "..." if len(cookie) > 30 else cookie,
        "test_item": test_item,
    }

    try:
        rows = await history_service._fetch_from_steam(test_item)
        result["steam_status"] = "ok"
        result["rows_fetched"] = len(rows)
    except Exception as exc:
        result["steam_status"] = "error"
        result["fetch_error"] = str(exc)
        return result

    if rows:
        try:
            history_service._upsert_rows(rows)
            result["upsert_status"] = "ok"
            result["rows_upserted"] = len(rows)
        except Exception as exc:
            result["upsert_status"] = "error"
            result["upsert_error"] = str(exc)

        # Verify by reading back
        cached = history_service._read_cached(test_item)
        result["rows_in_db"] = len(cached)

    return result


class PricePoint(BaseModel):
    price_date: str    # ISO date string e.g. "2024-01-15"
    price_usd: float
    volume: Optional[int]


@router.get("/{market_hash_name:path}", response_model=list[PricePoint])
async def get_item_history(market_hash_name: str):
    """
    Return up to 1 year of daily price history for the given item.
    market_hash_name should be URL-encoded (e.g. "AK-47%20%7C%20Redline%20(Field-Tested)").
    Fetches from Steam and caches in Supabase if data is missing or older than 7 days.
    """
    name = unquote(market_hash_name)
    if not name:
        raise HTTPException(status_code=400, detail="market_hash_name is required.")

    rows = await history_service.get_price_history(name)
    if not rows:
        raise HTTPException(
            status_code=404,
            detail=f"No price history available for {name!r}. "
                   "Steam may not have data for this item, or it may be rate-limited.",
        )

    return [
        PricePoint(
            price_date=row["price_date"],
            price_usd=float(row["price_usd"]),
            volume=row.get("volume"),
        )
        for row in rows
    ]
