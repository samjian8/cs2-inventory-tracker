"""
Steam OpenID 2.0 authentication helpers and Steam Web API client.

OpenID flow:
  1. Redirect user to Steam with get_login_url()
  2. Steam redirects back to our callback with openid.* query params
  3. Call verify_callback() to confirm with Steam and extract SteamID64
  4. Optionally call get_player_summary() to fetch display name / avatar
"""
import re
from urllib.parse import urlencode
from typing import Optional

import httpx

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
