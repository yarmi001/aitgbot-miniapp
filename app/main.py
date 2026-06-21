from fastapi import FastAPI
from app.core.config import settings
from app.routers import health, articles

app = FastAPI(title="AI TG Bot Backend", debug=settings.debug)

app.include_router(health.router)
app.include_router(articles.router)


@app.on_event("startup")
async def startup_event():
    # TODO: start bot polling or webhook here
    # from app.bot import start_bot
    # asyncio.create_task(start_bot())
    pass
