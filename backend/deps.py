"""Shared FastAPI dependencies."""
from fastapi import Depends, HTTPException, Request
from jose import jwt

from .config import settings


def get_current_user(request: Request) -> dict:
    """
    Decode the Bearer JWT and return the payload dict.
    Keys: sub (user UUID), steam_id (SteamID64 string).
    """
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing token.")

    token = auth_header.removeprefix("Bearer ")
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid or expired token.")
