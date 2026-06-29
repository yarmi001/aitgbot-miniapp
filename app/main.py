import asyncio
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from app.core.config import settings
from app.routers import health, articles, api

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Wrap background tasks so a single crash never tears the app down."""
    tasks = []

    from app.core.scheduler import start_scheduler, stop_scheduler
    try:
        start_scheduler()
    except Exception:
        logger.exception("Scheduler failed to start; continuing without it.")

    if settings.telegram_bot_token:
        try:
            from app.bot import start_polling
            tasks.append(asyncio.create_task(start_polling(), name="bot_polling"))
        except Exception:
            logger.exception("Bot polling task failed to start.")
    else:
        logger.warning("TELEGRAM_BOT_TOKEN is empty; bot polling disabled.")

    yield

    for task in tasks:
        task.cancel()
    for task in tasks:
        try:
            await task
        except asyncio.CancelledError:
            pass
        except Exception:
            logger.exception("Background task raised on shutdown")
    try:
        stop_scheduler()
    except Exception:
        logger.exception("Scheduler shutdown failed")


# Mini App is allowed to call our API from the same origin after being
# served from this same FastAPI instance. For separate hosting, extend this.
_allowed_origins = [
    "https://web.telegram.org",  # Telegram web client hosts the WebApp
    "http://localhost:5173",      # Vite dev
    "http://127.0.0.1:5173",
]

app = FastAPI(title="AI TG Bot Backend", debug=settings.debug, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(articles.router)
app.include_router(api.router)

# Serve the built Mini App at /miniapp/* from /miniapp/dist (Vite output).
# Single-source distribution keeps CORS same-origin and avoids separate hosting.
_miniapp_dist = Path(__file__).resolve().parent.parent / "miniapp" / "dist"
if _miniapp_dist.is_dir():
    app.mount("/miniapp", StaticFiles(directory=_miniapp_dist, html=True), name="miniapp")

    @app.get("/miniapp")
    async def miniapp_root():
        return FileResponse(_miniapp_dist / "index.html")
else:
    logger.info("Mini App not built at %s; /miniapp will 404", _miniapp_dist)
