from fastapi import APIRouter
from sqlalchemy import text
from app.core.database import async_session

router = APIRouter()


@router.get("/health")
async def health_check():
    """Real healthcheck — verifies DB connectivity via SELECT 1."""
    try:
        async with async_session() as session:
            await session.execute(text("SELECT 1"))
        return {"status": "ok", "db": "ok"}
    except Exception as e:
        return {"status": "degraded", "db": "error", "detail": str(e)}
