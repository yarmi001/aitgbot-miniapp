from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.core.database import get_db
from app.models import Article
from app.routers.schemas import ArticleOut

router = APIRouter(prefix="/articles", tags=["articles"])


@router.get("/", response_model=list[ArticleOut])
async def list_articles(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
):
    """All articles sorted by date (desc) for testing/admin purposes.
    For personal feed, use /api/feed."""
    result = await db.execute(
        select(Article)
        .options(selectinload(Article.topic))
        .order_by(Article.published_at.desc())
        .offset(offset)
        .limit(limit)
    )
    return result.scalars().all()
