import logging
from datetime import datetime, timezone
from aiogram import Bot
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from app.models import User, UserSubscription, Article
from app.core.database import async_session

logger = logging.getLogger(__name__)

DIGEST_MAX_COUNT = 50  # Upper bound for /settings and PUT /api/settings


async def get_digest_articles(session: AsyncSession, user: User, limit: int) -> list[Article]:
    """
    Collect articles for user's subscriptions, newer than the last digest run.
    Does NOT filter by read_history — that's a Mini App stage 3 concern.
    """
    subs = await session.execute(
        select(UserSubscription.topic_id).where(UserSubscription.user_id == user.id)
    )
    topic_ids = [row[0] for row in subs.fetchall()]
    if not topic_ids:
        return []

    query = (
        select(Article)
        .where(Article.topic_id.in_(topic_ids))
        .order_by(Article.published_at.desc())
        .limit(limit)
    )
    if user.last_digest_at:
        query = query.where(Article.published_at > user.last_digest_at)

    # Eager-load topic to avoid async lazy-load issues on access in format_digest_message
    result = await session.execute(query.options(selectinload(Article.topic)))
    return list(result.scalars().all())


def format_digest_message(articles: list[Article]) -> str:
    if not articles:
        return "Нет новых статей по твоим темам с последнего дайджеста."

    lines = [f"<b>Твой дайджест — {len(articles)} статей:</b>\n"]
    for i, a in enumerate(articles, 1):
        topic_name = a.topic.name if a.topic else "Без темы"
        lines.append(
            f"{i}. <b>{a.title}</b>\n"
            f"   <i>{topic_name}</i>\n"
            f"   {a.summary or ''}\n"
            f"   <a href=\"{a.url}\">Читать</a>\n"
        )
    return "\n".join(lines)


async def send_digest_to_user(bot: Bot, user: User, session: AsyncSession) -> bool:
    """
    Send digest to one user. Returns True on success.
    Skips empty digests (don't spam + don't move last_digest_at).
    """
    articles = await get_digest_articles(session, user, user.digest_count)
    if not articles:
        logger.debug(f"No digest articles for user {user.tg_id}, skipping send")
        return False

    try:
        text = format_digest_message(articles)
        await bot.send_message(user.tg_id, text, parse_mode="HTML", disable_web_page_preview=True)
        user.last_digest_at = datetime.now(timezone.utc)
        await session.commit()
        return True
    except Exception as e:
        logger.warning(f"Failed to send digest to {user.tg_id}: {e}")
        await session.rollback()
        return False


async def check_and_send_digests(bot: Bot) -> None:
    """Called every minute by APScheduler. Per-user error isolation."""
    now_utc = datetime.now(timezone.utc)
    current_time = now_utc.strftime("%H:%M")

    async with async_session() as session:
        result = await session.execute(
            select(User).where(User.digest_time == current_time)
        )
        users = list(result.scalars().all())

    if not users:
        return

    sent_count = 0
    for user in users:
        try:
            async with async_session() as session:
                if await send_digest_to_user(bot, user, session):
                    sent_count += 1
        except Exception as e:
            logger.warning(f"Digest send failed for user {user.tg_id}: {e}")
            continue

    if sent_count:
        logger.info(f"Digest sent to {sent_count}/{len(users)} users at {current_time}")
