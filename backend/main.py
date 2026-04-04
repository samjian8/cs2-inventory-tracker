import logging
from contextlib import asynccontextmanager

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .routers import auth, inventory
from .routers import snapshots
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


@app.get("/health")
async def health():
    return {"status": "ok"}
