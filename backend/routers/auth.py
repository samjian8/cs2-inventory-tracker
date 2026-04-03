from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from jose import jwt

from ..config import settings
from ..database import get_supabase
from ..services import steam as steam_service

router = APIRouter(prefix="/auth", tags=["auth"])

_TOKEN_EXPIRE_DAYS = 30


def _make_callback_url() -> str:
    return f"{settings.backend_url}/auth/steam/callback"


def _create_jwt(user_id: str, steam_id: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(days=_TOKEN_EXPIRE_DAYS)
    payload = {
        "sub": user_id,
        "steam_id": steam_id,
        "exp": expire,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


@router.get("/steam/login")
async def steam_login():
    """Redirect the user to Steam's OpenID login page."""
    url = steam_service.get_login_url(
        return_to=_make_callback_url(),
        realm=settings.backend_url,
    )
    return RedirectResponse(url)


@router.get("/steam/callback")
async def steam_callback(request: Request):
    """
    Steam redirects here after the user authenticates.
    Verifies the OpenID response, upserts the user in Supabase,
    mints a JWT, and redirects to the frontend with the token.
    """
    params = dict(request.query_params)

    steam_id = await steam_service.verify_callback(params)
    if not steam_id:
        raise HTTPException(status_code=400, detail="Steam authentication failed.")

    # Fetch display name / avatar if we have a Steam API key
    profile = await steam_service.get_player_summary(steam_id, settings.steam_api_key)

    db = get_supabase()

    # Upsert user — on conflict (steam_id) update name/avatar
    result = (
        db.table("users")
        .upsert(
            {
                "steam_id": steam_id,
                "steam_display_name": profile.get("steam_display_name"),
                "avatar_url": profile.get("avatar_url"),
            },
            on_conflict="steam_id",
        )
        .execute()
    )

    if not result.data:
        raise HTTPException(status_code=500, detail="Failed to save user.")

    user = result.data[0]
    token = _create_jwt(user_id=user["id"], steam_id=steam_id)

    redirect_url = f"{settings.frontend_url}/auth/callback?token={token}"
    return RedirectResponse(redirect_url)


@router.get("/me")
async def get_me(request: Request):
    """
    Decode the JWT from the Authorization header and return user info.
    Frontend calls this on load to check if the session is still valid.
    """
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing token.")

    token = auth_header.removeprefix("Bearer ")
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token.")

    db = get_supabase()
    result = db.table("users").select("*").eq("id", payload["sub"]).single().execute()

    if not result.data:
        raise HTTPException(status_code=404, detail="User not found.")

    return result.data
