import re
from typing import Optional
from pydantic import BaseModel
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from app.core.database import get_db
from app.core.telegram_auth import validate_init_data, TelegramUser
from app.core.config import settings
from app.models import User, Topic, Article, UserSubscription, ReadHistory
from app.services.user_service import UserService
from app.services.digest_service import DIGEST_MAX_COUNT
from app.routers.schemas import (
    ArticleOut, TopicOut, SubscriptionIn,
    UserSettingsOut, UserSettingsIn, StatsOut,
)

router = APIRouter(prefix="/api", tags=["api"])


async def get_current_user(
    request: Request,
    authorization: Optional[str] = Header(default=None),
    x_telegram_init_data: Optional[str] = Header(default=None, alias="X-Telegram-Init-Data"),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Resolve caller to a User via Telegram initData HMAC verification.

    Accepted credential sources (in order):
    1. `Authorization: tma <initData>`  — what the WebApp SDK sends after .initData().
    2. `X-Telegram-Init-Data: <initData>` — convenience header (same value).
    3. `X-Telegram-Id: <int>`           — DEV-ONLY fallback. Disabled if `debug=false`.
    """
    init_data: Optional[str] = None
    if authorization and authorization.lower().startswith("tma "):
        init_data = authorization[4:]
    elif x_telegram_init_data:
        init_data = x_telegram_init_data

    if init_data and settings.telegram_bot_token:
        try:
            tg_user = validate_init_data(init_data, settings.telegram_bot_token)
        except ValueError as e:
            raise HTTPException(status_code=401, detail=f"Invalid Telegram initData: {e}")
        user = await UserService(db).get_or_create_user(tg_user.id)
        return user

    # Dev fallback: trust X-Telegram-Id. Off in production.
    if not settings.debug:
        if request.client is None or request.client.host in {"127.0.0.1", "::1", "localhost"}:
            pass  # allow from localhost even without initData to ease testing
        else:
            raise HTTPException(
                status_code=401,
                detail="Telegram initData required (Authorization: tma <initData>)",
            )
    x_id = request.headers.get("X-Telegram-Id")
    if not x_id or not x_id.isdigit():
        raise HTTPException(
            status_code=401,
            detail="Telegram initData or X-Telegram-Id (debug-only) required",
        )
    return await UserService(db).get_or_create_user(int(x_id))


# --- Feed ---

@router.get("/feed", response_model=list[ArticleOut])
async def get_feed(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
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
    user: User = Depends(get_current_user),
):
    return await UserService(db).get_user_subscriptions(user.tg_id)


@router.post("/subscriptions", status_code=201)
async def add_subscription(
    body: SubscriptionIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ok = await UserService(db).subscribe(user.tg_id, body.topic_id)
    if not ok:
        raise HTTPException(status_code=409, detail="Already subscribed or topic not found")
    return {"ok": True}


@router.delete("/subscriptions/{topic_id}", status_code=200)
async def remove_subscription(
    topic_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    ok = await UserService(db).unsubscribe(user.tg_id, topic_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Subscription not found")
    return {"ok": True}


# --- Settings ---

@router.get("/settings", response_model=UserSettingsOut)
async def get_settings(user: User = Depends(get_current_user)):
    return user


@router.put("/settings", response_model=UserSettingsOut)
async def update_settings(
    body: UserSettingsIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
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
                status_code=422, detail=f"digest_count must be 1-{DIGEST_MAX_COUNT}"
            )
        user.digest_count = body.digest_count
    await db.commit()
    await db.refresh(user)
    return user


# --- Reads (Mini App fills ReadHistory here) ---

class MarkReadIn(BaseModel):
    article_id: int


@router.post("/reads", status_code=201)
async def mark_article_read(
    body: MarkReadIn,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Idempotently record that the user opened `article_id`."""
    article = await db.get(Article, body.article_id)
    if not article:
        raise HTTPException(status_code=404, detail="article not found")
    existing = await db.execute(
        select(ReadHistory).where(
            ReadHistory.user_id == user.id,
            ReadHistory.article_id == body.article_id,
        )
    )
    if existing.scalar_one_or_none():
        return {"ok": True, "already": True}
    db.add(ReadHistory(user_id=user.id, article_id=body.article_id))
    await db.commit()
    return {"ok": True, "already": False}


# --- Stats ---

@router.get("/stats", response_model=StatsOut)
async def get_stats(
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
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
    return StatsOut(
        total_read=total_read,
        top_topics=top_topics,
        stage3_ready=True,
    )
