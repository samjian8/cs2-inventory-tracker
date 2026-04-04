"""
Portfolio snapshot endpoints.

GET /snapshots  — returns the authenticated user's portfolio_snapshots,
                  ordered by date ascending (oldest first, for charts).
"""
import logging
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ..database import get_supabase
from ..deps import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/snapshots", tags=["snapshots"])


class PortfolioSnapshot(BaseModel):
    snapshot_date: date
    total_value_usd: float
    item_count: Optional[int]


@router.get("", response_model=list[PortfolioSnapshot])
async def get_snapshots(current_user: dict = Depends(get_current_user)):
    user_id: str = current_user["sub"]
    db = get_supabase()

    result = (
        db.table("portfolio_snapshots")
        .select("snapshot_date, total_value_usd, item_count")
        .eq("user_id", user_id)
        .order("snapshot_date", desc=False)
        .execute()
    )
    return result.data or []
