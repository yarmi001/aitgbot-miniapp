import re
from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from app.core.database import get_db
from app.models import User, Topic, Article, UserSubscription, ReadHistory
from app.services.user_service import UserService
from app.services.digest_service import DIGEST_MAX_COUNT
from app.routers.schemas import (
    ArticleOut, TopicOut, SubscriptionIn,
    UserSettingsOut, UserSettingsIn, StatsOut,
)

router = APIRouter(prefix="/api", tags=["api"])


async def get_authenticated_user(
    x_telegram_id: int = Header(..., description="Telegram user ID"),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Resolve an EXISTING user from X-Telegram-Id. 404 if not registered.

    Used for ALL endpoints (read + write). Avoids polluting users table on read.
    For Mini App (stage 3) this must be replaced with initData HMAC verification.
    """
    result = await db.execute(select(User).where(User.tg_id == x_telegram_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found. Send /start to the bot first.")
    return user


# --- Feed ---

@router.get("/feed", response_model=list[ArticleOut])
async def get_feed(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    """Personal feed: articles from user's subscribed topics."""
    subs = await db.execute(
        select(UserSubscription.topic_id).where(UserSubscription.user_id == user.id)
    )
    topic_ids = [r[0] for r in subs.fetchall()]
    if not topic_ids:
        return []
    result = await db.execute(
        select(Article)
        .where(Article.topic_id.in_(topic_ids))
        .options(selectinload(Article.topic))
        .order_by(Article.published_at.desc())
        .offset(offset)
        .limit(limit)
    )
    return result.scalars().all()


# --- Topics ---

@router.get("/topics", response_model=list[TopicOut])
async def list_topics(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Topic).order_by(Topic.name))
    return result.scalars().all()


# --- Subscriptions ---

@router.get("/subscriptions", response_model=list[TopicOut])
async def get_subscriptions(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    return await UserService(db).get_user_subscriptions(user.tg_id)


@router.post("/subscriptions", status_code=201)
async def add_subscription(
    body: SubscriptionIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    # /api write endpoints may auto-create user (Mini App stage 3 will gate this)
    ok = await UserService(db).subscribe(user.tg_id, body.topic_id)
    if not ok:
        raise HTTPException(status_code=409, detail="Already subscribed or topic not found")
    return {"ok": True}


@router.delete("/subscriptions/{topic_id}", status_code=200)
async def remove_subscription(
    topic_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    ok = await UserService(db).unsubscribe(user.tg_id, topic_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Subscription not found")
    return {"ok": True}


# --- Settings ---

@router.get("/settings", response_model=UserSettingsOut)
async def get_settings(user: User = Depends(get_authenticated_user)):
    return user


@router.put("/settings", response_model=UserSettingsOut)
async def update_settings(
    body: UserSettingsIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    if body.digest_time is not None:
        if not re.match(r"^\d{2}:\d{2}$", body.digest_time):
            raise HTTPException(status_code=422, detail="digest_time must be HH:MM")
        h, m = int(body.digest_time[:2]), int(body.digest_time[3:])
        if h > 23 or m > 59:
            raise HTTPException(status_code=422, detail="Invalid time value")
        user.digest_time = body.digest_time
    if body.digest_count is not None:
        if not (1 <= body.digest_count <= DIGEST_MAX_COUNT):
            raise HTTPException(
                status_code=422,
                detail=f"digest_count must be 1-{DIGEST_MAX_COUNT}",
            )
        user.digest_count = body.digest_count
    await db.commit()
    await db.refresh(user)
    return user


# --- Stats (stage 3 placeholder) ---

@router.get("/stats", response_model=StatsOut)
async def get_stats(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_authenticated_user),
):
    """Stage 3 placeholder. read_history is filled from Mini App, not yet wired."""
    total = await db.execute(
        select(func.count(ReadHistory.id)).where(ReadHistory.user_id == user.id)
    )
    total_read = total.scalar_one() or 0

    top = await db.execute(
        select(Topic, func.count(ReadHistory.id).label("cnt"))
        .join(Article, Article.topic_id == Topic.id)
        .join(ReadHistory, ReadHistory.article_id == Article.id)
        .where(ReadHistory.user_id == user.id)
        .group_by(Topic.id)
        .order_by(func.count(ReadHistory.id).desc())
        .limit(3)
    )
    top_topics = [row[0] for row in top.fetchall()]
    return StatsOut(total_read=total_read, top_topics=top_topics, stage3_ready=False)
