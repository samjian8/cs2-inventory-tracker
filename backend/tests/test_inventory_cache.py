"""
Tests for the inventory sync cache (the Steam 429 / rate-limit fix).
"""
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from fastapi.testclient import TestClient

import backend.routers.inventory as inv_module

JWT_PAYLOAD = {"sub": "user-1", "steam_id": "76561198000000001"}

STEAM_ITEMS = [
    {"asset_id": "111", "market_hash_name": "AK-47 | Redline (Field-Tested)", "icon_url": None},
]
PRICES = {"AK-47 | Redline (Field-Tested)": {"last_24h": "15.50"}}


def _make_db():
    db = MagicMock()
    select_chain = MagicMock()
    select_chain.execute.return_value = MagicMock(data=[])
    db.table.return_value.select.return_value.eq.return_value = select_chain
    db.table.return_value.upsert.return_value.execute.return_value = MagicMock(data=[])
    return db


def _client(db, user=JWT_PAYLOAD):
    from backend.main import app
    from backend.deps import get_current_user
    app.dependency_overrides[get_current_user] = lambda: user
    with patch.object(inv_module, "get_supabase", return_value=db):
        return TestClient(app, raise_server_exceptions=True)


def test_second_request_hits_cache_not_steam():
    """Steam is only called once; repeated requests within TTL use the cache."""
    inv_module._inventory_cache.clear()
    db = _make_db()

    with (
        patch.object(inv_module.steam_service, "get_inventory", new_callable=AsyncMock, return_value=STEAM_ITEMS) as mock_steam,
        patch.object(inv_module.pricing_service, "get_prices", new_callable=AsyncMock, return_value=PRICES),
        patch.object(inv_module, "get_supabase", return_value=db),
    ):
        client = _client(db)
        r1 = client.get("/inventory/sync")
        r2 = client.get("/inventory/sync")

    assert r1.status_code == 200
    assert r2.status_code == 200
    assert mock_steam.call_count == 1


def test_cache_expires_after_ttl():
    """After TTL expires, Steam is called again on the next request."""
    inv_module._inventory_cache.clear()
    db = _make_db()

    with (
        patch.object(inv_module.steam_service, "get_inventory", new_callable=AsyncMock, return_value=STEAM_ITEMS) as mock_steam,
        patch.object(inv_module.pricing_service, "get_prices", new_callable=AsyncMock, return_value=PRICES),
        patch.object(inv_module, "get_supabase", return_value=db),
    ):
        client = _client(db)
        client.get("/inventory/sync")

        # Manually expire the cache entry
        uid = JWT_PAYLOAD["sub"]
        fetched_at, data = inv_module._inventory_cache[uid]
        inv_module._inventory_cache[uid] = (fetched_at - inv_module.CACHE_TTL - 1, data)

        client.get("/inventory/sync")

    assert mock_steam.call_count == 2


def test_cache_isolated_per_user():
    """Two different users each trigger their own Steam fetch."""
    inv_module._inventory_cache.clear()
    db = _make_db()

    user_a = {"sub": "user-a", "steam_id": "111"}
    user_b = {"sub": "user-b", "steam_id": "222"}

    from backend.main import app
    from backend.deps import get_current_user

    with (
        patch.object(inv_module.steam_service, "get_inventory", new_callable=AsyncMock, return_value=STEAM_ITEMS) as mock_steam,
        patch.object(inv_module.pricing_service, "get_prices", new_callable=AsyncMock, return_value=PRICES),
        patch.object(inv_module, "get_supabase", return_value=db),
    ):
        for user in (user_a, user_b):
            app.dependency_overrides[get_current_user] = lambda u=user: u
            TestClient(app).get("/inventory/sync")

    assert mock_steam.call_count == 2
