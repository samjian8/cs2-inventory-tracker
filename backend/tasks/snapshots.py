"""
Daily portfolio snapshot job.

Runs once per day via APScheduler (AsyncIOScheduler). For every user who has
inventory items, calculates their current total portfolio value and inserts a
row into portfolio_snapshots. Upserted on (user_id, snapshot_date) so it is
safe to re-run.
"""
import logging
from datetime import date

from ..database import get_supabase
from ..services import pricing as pricing_service

logger = logging.getLogger(__name__)


async def take_snapshots() -> None:
    db = get_supabase()

    # Fetch all distinct user_ids that have inventory items
    result = (
        db.table("inventory_items")
        .select("user_id, market_hash_name")
        .execute()
    )
    rows = result.data or []
    if not rows:
        logger.info("snapshot job: no inventory items found, skipping")
        return

    # Group items by user
    user_items: dict[str, list[str]] = {}
    for row in rows:
        user_items.setdefault(row["user_id"], []).append(row["market_hash_name"])

    # Load prices once for all users
    try:
        prices = await pricing_service.get_prices()
    except Exception:
        logger.exception("snapshot job: failed to fetch prices, aborting")
        return

    if not prices:
        logger.warning("snapshot job: price data is empty, aborting to avoid $0 snapshots")
        return

    today = date.today().isoformat()
    snapshots = []
    for user_id, names in user_items.items():
        total = sum(
            pricing_service.extract_price(prices, name) or 0.0
            for name in names
        )
        snapshots.append(
            {
                "user_id": user_id,
                "snapshot_date": today,
                "total_value_usd": round(total, 2),
                "item_count": len(names),
            }
        )

    db.table("portfolio_snapshots").upsert(
        snapshots,
        on_conflict="user_id,snapshot_date",
    ).execute()

    logger.info(
        "snapshot job: inserted/updated %d snapshots for %s",
        len(snapshots),
        today,
    )
