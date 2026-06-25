import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.core.config import settings
from app.routers import health, articles, api

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    tasks = []

    # Start APScheduler (RSS parsing + digest checks)
    from app.core.scheduler import start_scheduler, stop_scheduler
    scheduler = start_scheduler()

    # Start bot polling
    if settings.telegram_bot_token:
        from app.bot import start_polling
        tasks.append(asyncio.create_task(start_polling()))

    yield

    # Shutdown
    stop_scheduler()
    for task in tasks:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="AI TG Bot Backend", debug=settings.debug, lifespan=lifespan)

app.include_router(health.router)
app.include_router(articles.router)
app.include_router(api.router)
