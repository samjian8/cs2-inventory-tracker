import logging
import sys
from contextlib import asynccontextmanager

# Show INFO-level logs from our code (uvicorn only configures its own loggers)
logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s:%(name)s: %(message)s",
    stream=sys.stderr,
)

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .routers import auth, inventory
from .routers import snapshots, history, signals
from .tasks.snapshots import take_snapshots

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler = AsyncIOScheduler()
    # Run daily at 02:00 UTC
    scheduler.add_job(
        take_snapshots,
        trigger=CronTrigger(hour=2, minute=0, timezone="UTC"),
        id="daily_snapshot",
        replace_existing=True,
    )
    scheduler.start()
    logger.info("APScheduler started — daily snapshot job scheduled at 02:00 UTC")
    if not settings.steam_session_cookie:
        logger.warning(
            "STEAM_SESSION_COOKIE is not set — Steam price history fetches will fail (HTTP 400). "
            "See backend/.env.example for instructions."
        )
    yield
    scheduler.shutdown(wait=False)
    logger.info("APScheduler stopped")


app = FastAPI(title="CS2 Portfolio Tracker API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(inventory.router)
app.include_router(snapshots.router)
app.include_router(history.router)
app.include_router(signals.router)


@app.get("/health")
async def health():
    return {"status": "ok"}
