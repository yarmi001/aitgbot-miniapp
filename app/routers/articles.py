from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.core.database import get_db
from app.models import Article

router = APIRouter(prefix="/articles", tags=["articles"])


@router.get("/")
async def list_articles(limit: int = 20, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Article).limit(limit))
    return result.scalars().all()
