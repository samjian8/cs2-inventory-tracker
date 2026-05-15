"""
Inventory sync endpoint.

GET /inventory/sync
  - Fetches the authenticated user's CS2 Steam inventory
  - Looks up current prices from CSGOTrader
  - Upserts items into inventory_items table
  - Returns enriched item list

Steam is rate-limited, so inventory results are cached in-process for
CACHE_TTL seconds per user. Repeated dashboard loads within that window
return the cached result without hitting Steam again.
"""
import logging
import time
from datetime import datetime, timezone
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

from ..config import settings
from ..database import get_supabase
from ..deps import get_current_user
from ..services import steam as steam_service
from ..services import pricing as pricing_service

router = APIRouter(prefix="/inventory", tags=["inventory"])

CACHE_TTL = 600  # 10 minutes
# { user_id: (fetched_at_monotonic, list[InventoryItem]) }
_inventory_cache: dict[str, tuple[float, list]] = {}


class InventoryItem(BaseModel):
    asset_id: str
    market_hash_name: str
    icon_url: Optional[str]
    current_price_usd: Optional[float]
    cost_basis_usd: Optional[float]


class CostBasisUpdate(BaseModel):
    cost_basis_usd: Optional[float] = Field(None, ge=0)


@router.patch("/{asset_id}/cost-basis")
async def update_cost_basis(
    asset_id: str,
    body: CostBasisUpdate,
    current_user: dict = Depends(get_current_user),
):
    user_id: str = current_user["sub"]
    db = get_supabase()

    result = (
        db.table("inventory_items")
        .update({"cost_basis_usd": body.cost_basis_usd})
        .eq("user_id", user_id)
        .eq("asset_id", asset_id)
        .execute()
    )

    if not result.data:
        raise HTTPException(status_code=404, detail="Item not found.")

    # Invalidate cached inventory so next sync returns fresh data
    _inventory_cache.pop(user_id, None)

    return {"asset_id": asset_id, "cost_basis_usd": body.cost_basis_usd}


@router.get("/sync", response_model=list[InventoryItem])
async def sync_inventory(current_user: dict = Depends(get_current_user)):
    user_id: str = current_user["sub"]
    steam_id: str = current_user["steam_id"]

    # 0. Return cached result if still fresh
    cached = _inventory_cache.get(user_id)
    if cached and (time.monotonic() - cached[0]) < CACHE_TTL:
        logger.info("inventory cache hit for user %s", user_id)
        return cached[1]

    # 1. Fetch inventory from Steam
    try:
        raw_items = await steam_service.get_inventory(steam_id)
    except httpx.HTTPStatusError as exc:
        logger.error(
            "Steam inventory request failed: HTTP %s — %s",
            exc.response.status_code,
            exc.response.text[:200],
        )
        if exc.response.status_code == 429:
            if cached:
                logger.warning("Serving stale inventory for user %s due to Steam rate limit", user_id)
                return cached[1]
            raise HTTPException(
                status_code=429,
                detail="Steam is rate-limiting requests. Wait a few minutes and try again.",
            )
        if exc.response.status_code == 403:
            body = exc.response.text.lower()
            if not settings.steam_api_key or "forbidden" in body or "apikey" in body or "key" in body:
                raise HTTPException(
                    status_code=500,
                    detail="Steam API key is missing or invalid. Set STEAM_API_KEY in backend/.env.",
                )
            raise HTTPException(
                status_code=403,
                detail="Steam inventory is private. Make it public to use this feature.",
            )
        raise HTTPException(
            status_code=502,
            detail=f"Steam returned HTTP {exc.response.status_code}.",
        )
    except httpx.RequestError as exc:
        logger.error("Steam inventory connection error: %s", exc)
        raise HTTPException(status_code=502, detail="Could not reach Steam.")

    if not raw_items:
        _inventory_cache[user_id] = (time.monotonic(), [])
        return []

    # 2. Load prices
    prices = await pricing_service.get_prices()

    # 3. Fetch existing cost bases from DB so we can return them
    db = get_supabase()
    existing = (
        db.table("inventory_items")
        .select("asset_id, cost_basis_usd")
        .eq("user_id", user_id)
        .execute()
    )
    cost_basis_map: dict[str, Optional[float]] = {
        row["asset_id"]: row["cost_basis_usd"]
        for row in (existing.data or [])
    }

    # 4. Upsert all items into inventory_items, then purge items no longer in inventory
    now = datetime.now(timezone.utc).isoformat()
    current_asset_ids = [item["asset_id"] for item in raw_items]
    upsert_rows = [
        {
            "user_id": user_id,
            "asset_id": item["asset_id"],
            "market_hash_name": item["market_hash_name"],
            "icon_url": item["icon_url"],
            "last_seen_at": now,
        }
        for item in raw_items
    ]
    db.table("inventory_items").upsert(
        upsert_rows,
        on_conflict="user_id,asset_id",
    ).execute()
    # Remove items the user no longer owns (sold / traded away)
    db.table("inventory_items").delete().eq("user_id", user_id).not_.in_(
        "asset_id", current_asset_ids
    ).execute()

    # 5. Build enriched response
    result: list[InventoryItem] = []
    for item in raw_items:
        result.append(
            InventoryItem(
                asset_id=item["asset_id"],
                market_hash_name=item["market_hash_name"],
                icon_url=item["icon_url"],
                current_price_usd=pricing_service.extract_price(
                    prices, item["market_hash_name"]
                ),
                cost_basis_usd=cost_basis_map.get(item["asset_id"]),
            )
        )

    _inventory_cache[user_id] = (time.monotonic(), result)
    return result
