from pydantic import BaseModel
from datetime import datetime


class User(BaseModel):
    id: str
    steam_id: str
    steam_display_name: str | None = None
    avatar_url: str | None = None
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: User
