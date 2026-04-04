"""
Tests for backend/tasks/snapshots.py — the daily snapshot cron job.
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

import backend.tasks.snapshots as snap_module


def _make_db(inventory_rows):
    db = MagicMock()
    select_chain = MagicMock()
    select_chain.execute.return_value = MagicMock(data=inventory_rows)
    db.table.return_value.select.return_value = select_chain
    db.table.return_value.upsert.return_value.execute.return_value = MagicMock(data=[])
    return db


@pytest.mark.asyncio
async def test_take_snapshots_no_items():
    """Job exits early and skips pricing when there are no inventory items."""
    db = _make_db([])
    with (
        patch.object(snap_module, "get_supabase", return_value=db),
        patch.object(snap_module.pricing_service, "get_prices", new_callable=AsyncMock) as mock_prices,
    ):
        await snap_module.take_snapshots()

    mock_prices.assert_not_called()
    db.table.return_value.upsert.assert_not_called()


@pytest.mark.asyncio
async def test_take_snapshots_single_user():
    """Snapshot row has correct total and item count for one user."""
    rows = [
        {"user_id": "user-1", "market_hash_name": "AK-47 | Redline (Field-Tested)"},
        {"user_id": "user-1", "market_hash_name": "AWP | Asiimov (Battle-Scarred)"},
    ]
    prices = {
        "AK-47 | Redline (Field-Tested)": {"last_24h": "15.50"},
        "AWP | Asiimov (Battle-Scarred)": {"last_24h": "30.00"},
    }
    db = _make_db(rows)

    with (
        patch.object(snap_module, "get_supabase", return_value=db),
        patch.object(snap_module.pricing_service, "get_prices", new_callable=AsyncMock, return_value=prices),
        patch.object(snap_module, "date") as mock_date,
    ):
        mock_date.today.return_value.isoformat.return_value = "2026-04-03"
        await snap_module.take_snapshots()

    upserted = db.table.return_value.upsert.call_args[0][0]
    assert len(upserted) == 1
    assert upserted[0]["user_id"] == "user-1"
    assert upserted[0]["total_value_usd"] == 45.50
    assert upserted[0]["item_count"] == 2
    assert upserted[0]["snapshot_date"] == "2026-04-03"


@pytest.mark.asyncio
async def test_take_snapshots_multiple_users():
    """Each user gets their own snapshot row with independent totals."""
    rows = [
        {"user_id": "user-1", "market_hash_name": "AK-47 | Redline (Field-Tested)"},
        {"user_id": "user-2", "market_hash_name": "AWP | Asiimov (Battle-Scarred)"},
        {"user_id": "user-2", "market_hash_name": "Karambit | Doppler (Factory New)"},
    ]
    prices = {
        "AK-47 | Redline (Field-Tested)": {"last_24h": "15.50"},
        "AWP | Asiimov (Battle-Scarred)": {"last_24h": "30.00"},
        "Karambit | Doppler (Factory New)": {"last_24h": "500.00"},
    }
    db = _make_db(rows)

    with (
        patch.object(snap_module, "get_supabase", return_value=db),
        patch.object(snap_module.pricing_service, "get_prices", new_callable=AsyncMock, return_value=prices),
        patch.object(snap_module, "date") as mock_date,
    ):
        mock_date.today.return_value.isoformat.return_value = "2026-04-03"
        await snap_module.take_snapshots()

    upserted = db.table.return_value.upsert.call_args[0][0]
    by_user = {r["user_id"]: r for r in upserted}

    assert by_user["user-1"]["total_value_usd"] == 15.50
    assert by_user["user-1"]["item_count"] == 1
    assert by_user["user-2"]["total_value_usd"] == 530.00
    assert by_user["user-2"]["item_count"] == 2


@pytest.mark.asyncio
async def test_take_snapshots_unpriced_items_count_as_zero():
    """Items without a price contribute $0 to total but are still counted."""
    rows = [
        {"user_id": "user-1", "market_hash_name": "Known Item"},
        {"user_id": "user-1", "market_hash_name": "Unknown Item"},
    ]
    prices = {"Known Item": {"last_24h": "10.00"}}
    db = _make_db(rows)

    with (
        patch.object(snap_module, "get_supabase", return_value=db),
        patch.object(snap_module.pricing_service, "get_prices", new_callable=AsyncMock, return_value=prices),
        patch.object(snap_module, "date") as mock_date,
    ):
        mock_date.today.return_value.isoformat.return_value = "2026-04-03"
        await snap_module.take_snapshots()

    upserted = db.table.return_value.upsert.call_args[0][0]
    assert upserted[0]["total_value_usd"] == 10.00
    assert upserted[0]["item_count"] == 2


@pytest.mark.asyncio
async def test_take_snapshots_price_fetch_failure_aborts():
    """If pricing throws, no upsert is attempted and the exception is swallowed."""
    rows = [{"user_id": "user-1", "market_hash_name": "AK-47 | Redline (Field-Tested)"}]
    db = _make_db(rows)

    with (
        patch.object(snap_module, "get_supabase", return_value=db),
        patch.object(
            snap_module.pricing_service, "get_prices",
            new_callable=AsyncMock, side_effect=Exception("network error"),
        ),
    ):
        await snap_module.take_snapshots()  # must not raise

    db.table.return_value.upsert.assert_not_called()


@pytest.mark.asyncio
async def test_take_snapshots_empty_price_data_aborts():
    """If pricing returns an empty dict, no $0 snapshot is written."""
    rows = [{"user_id": "user-1", "market_hash_name": "AK-47 | Redline (Field-Tested)"}]
    db = _make_db(rows)

    with (
        patch.object(snap_module, "get_supabase", return_value=db),
        patch.object(snap_module.pricing_service, "get_prices", new_callable=AsyncMock, return_value={}),
    ):
        await snap_module.take_snapshots()

    db.table.return_value.upsert.assert_not_called()
