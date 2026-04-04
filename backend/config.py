from pathlib import Path
from pydantic_settings import BaseSettings

_ENV_FILE = Path(__file__).parent / ".env"


class Settings(BaseSettings):
    supabase_url: str
    supabase_service_key: str
    steam_api_key: str = ""
    # Steam pricehistory requires an authenticated session.
    # Get this from your browser: steamcommunity.com → DevTools → Application
    # → Cookies → steamcommunity.com → steamLoginSecure (copy the Value).
    steam_session_cookie: str = ""
    jwt_secret: str
    frontend_url: str = "http://localhost:3000"
    backend_url: str = "http://localhost:8000"

    class Config:
        env_file = _ENV_FILE


settings = Settings()
