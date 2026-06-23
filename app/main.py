import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.core.config import settings
from app.routers import health, articles


@asynccontextmanager
async def lifespan(app: FastAPI):
    tasks = []

    # Start bot polling
    if settings.telegram_bot_token:
        from app.bot import start_polling
        tasks.append(asyncio.create_task(start_polling()))

    # Start RSS parser scheduler
    from app.parsers.scheduler import run_parser_loop
    tasks.append(asyncio.create_task(run_parser_loop()))

    yield

    # Shutdown: cancel all background tasks
    for task in tasks:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(title="AI TG Bot Backend", debug=settings.debug, lifespan=lifespan)

app.include_router(health.router)
app.include_router(articles.router)
