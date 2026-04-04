"""
Tests for GET /snapshots endpoint.

get_supabase() is called directly in the router body (not via Depends),
so we patch it at the module level rather than using dependency_overrides.
"""
import pytest
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient

import backend.routers.snapshots as snap_router

JWT_PAYLOAD = {"sub": "user-1", "steam_id": "76561198000000001"}


def _make_db(rows):
    db = MagicMock()
    chain = MagicMock()
    chain.execute.return_value = MagicMock(data=rows)
    db.table.return_value.select.return_value.eq.return_value.order.return_value = chain
    return db


def _client(db):
    from backend.main import app
    from backend.deps import get_current_user
    app.dependency_overrides[get_current_user] = lambda: JWT_PAYLOAD
    with patch.object(snap_router, "get_supabase", return_value=db):
        yield TestClient(app, raise_server_exceptions=True)


def test_snapshots_returns_list():
    rows = [
        {"snapshot_date": "2026-04-01", "total_value_usd": 100.0, "item_count": 5},
        {"snapshot_date": "2026-04-02", "total_value_usd": 110.0, "item_count": 5},
    ]
    db = _make_db(rows)
    from backend.main import app
    from backend.deps import get_current_user
    app.dependency_overrides[get_current_user] = lambda: JWT_PAYLOAD

    with patch.object(snap_router, "get_supabase", return_value=db):
        client = TestClient(app, raise_server_exceptions=True)
        resp = client.get("/snapshots")

    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 2
    assert data[0]["snapshot_date"] == "2026-04-01"
    assert data[0]["total_value_usd"] == 100.0
    assert data[1]["total_value_usd"] == 110.0


def test_snapshots_empty():
    db = _make_db([])
    from backend.main import app
    from backend.deps import get_current_user
    app.dependency_overrides[get_current_user] = lambda: JWT_PAYLOAD

    with patch.object(snap_router, "get_supabase", return_value=db):
        client = TestClient(app, raise_server_exceptions=True)
        resp = client.get("/snapshots")

    assert resp.status_code == 200
    assert resp.json() == []


def test_snapshots_queries_correct_user():
    """Query must filter by the authenticated user's ID."""
    db = _make_db([])
    from backend.main import app
    from backend.deps import get_current_user
    app.dependency_overrides[get_current_user] = lambda: JWT_PAYLOAD

    with patch.object(snap_router, "get_supabase", return_value=db):
        TestClient(app).get("/snapshots")

    db.table.return_value.select.return_value.eq.assert_called_once_with("user_id", "user-1")


def test_snapshots_requires_auth():
    """Without a valid token, the endpoint must reject the request."""
    from backend.main import app
    app.dependency_overrides.clear()
    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/snapshots")
    assert resp.status_code in (401, 403)
