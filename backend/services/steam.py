"""
Steam OpenID 2.0 authentication helpers and Steam Web API client.

OpenID flow:
  1. Redirect user to Steam with get_login_url()
  2. Steam redirects back to our callback with openid.* query params
  3. Call verify_callback() to confirm with Steam and extract SteamID64
  4. Optionally call get_player_summary() to fetch display name / avatar
"""
import logging
import re
import time
from urllib.parse import urlencode
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

# Per-user inventory cache: {steam_id: (fetched_at, items)}
_inventory_cache: dict[str, tuple[float, list[dict]]] = {}
_INVENTORY_CACHE_TTL = 600  # 10 minutes

STEAM_OPENID_URL = "https://steamcommunity.com/openid/login"
_STEAM_ID_RE = re.compile(r"https://steamcommunity\.com/openid/id/(\d+)$")


def get_login_url(return_to: str, realm: str) -> str:
    params = {
        "openid.ns": "http://specs.openid.net/auth/2.0",
        "openid.mode": "checkid_setup",
        "openid.return_to": return_to,
        "openid.realm": realm,
        "openid.identity": "http://specs.openid.net/auth/2.0/identifier_select",
        "openid.claimed_id": "http://specs.openid.net/auth/2.0/identifier_select",
    }
    return f"{STEAM_OPENID_URL}?{urlencode(params)}"


async def verify_callback(params: dict) -> Optional[str]:
    """
    Verify Steam's OpenID response. Returns SteamID64 string if valid, None otherwise.
    params should be the raw query parameters from the callback request.
    """
    verify_params = {k: v for k, v in params.items()}
    verify_params["openid.mode"] = "check_authentication"

    async with httpx.AsyncClient() as client:
        resp = await client.post(STEAM_OPENID_URL, data=verify_params)

    if "is_valid:true" not in resp.text:
        return None

    claimed_id = params.get("openid.claimed_id", "")
    match = _STEAM_ID_RE.match(claimed_id)
    return match.group(1) if match else None


async def get_inventory(steam_id: str) -> list[dict]:
    """
    Fetch a user's CS2 inventory from the Steam community endpoint.
    Returns a list of dicts with asset_id, market_hash_name, and icon_url.
    Results are cached per user for 10 minutes.
    Raises httpx.HTTPStatusError on non-200 (e.g. 403 private inventory).
    """
    cached = _inventory_cache.get(steam_id)
    if cached and (time.monotonic() - cached[0]) < _INVENTORY_CACHE_TTL:
        return cached[1]

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Referer": "https://steamcommunity.com/",
        "Accept-Language": "en-US,en;q=0.9",
    }
    profile_url = f"https://steamcommunity.com/profiles/{steam_id}/inventory/"
    api_url = f"https://steamcommunity.com/inventory/{steam_id}/730/2"

    all_assets: list[dict] = []
    desc_map: dict[tuple[str, str], dict] = {}

    async with httpx.AsyncClient(
        timeout=20,
        headers=headers,
        follow_redirects=True,
    ) as client:
        # Visit the profile inventory page first to get session cookies.
        await client.get(
            profile_url,
            headers={
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            },
        )

        start_assetid: Optional[str] = None
        while True:
            params: dict = {"l": "english", "count": 75}
            if start_assetid:
                params["start_assetid"] = start_assetid

            resp = await client.get(
                api_url,
                params=params,
                headers={
                    "Referer": profile_url,
                    "Accept": "application/json",
                },
            )

            if resp.status_code == 429:
                if cached:
                    logger.warning(
                        "Steam rate-limited inventory fetch for %s; returning stale cache",
                        steam_id,
                    )
                    return cached[1]
                resp.raise_for_status()

            resp.raise_for_status()

            data = resp.json()
            if not data:
                break

            all_assets.extend(data.get("assets", []))
            for d in data.get("descriptions", []):
                key = (d.get("classid", ""), d.get("instanceid", ""))
                desc_map[key] = d

            # If more_items is truthy, Steam provides last_assetid for the next page
            if not data.get("more_items"):
                break
            start_assetid = data.get("last_assetid")
            if not start_assetid:
                break

    items: list[dict] = []
    for asset in all_assets:
        key = (asset.get("classid", ""), asset.get("instanceid", ""))
        desc = desc_map.get(key, {})

        icon = desc.get("icon_url", "")
        icon_url = f"https://steamcommunity-a.akamaihd.net/economy/image/{icon}" if icon else None

        items.append({
            "asset_id": asset.get("assetid"),
            "market_hash_name": desc.get("market_hash_name", ""),
            "icon_url": icon_url,
        })

    _inventory_cache[steam_id] = (time.monotonic(), items)
    return items


async def get_player_summary(steam_id: str, api_key: str) -> dict:
    """
    Fetch display name and avatar from Steam Web API.
    Returns empty dict if api_key is not set or request fails.
    """
    if not api_key:
        return {}

    url = "https://api.steampowered.com/ISteamUser/GetPlayerSummaries/v0002/"
    async with httpx.AsyncClient() as client:
        resp = await client.get(url, params={"key": api_key, "steamids": steam_id})

    if resp.status_code != 200:
        return {}

    players = resp.json().get("response", {}).get("players", [])
    if not players:
        return {}

    p = players[0]
    return {
        "steam_display_name": p.get("personaname"),
        "avatar_url": p.get("avatarfull"),
    }
