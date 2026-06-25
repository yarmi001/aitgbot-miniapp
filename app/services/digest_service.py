import logging
from datetime import datetime, timezone
from aiogram import Bot
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models import User, UserSubscription, Article, Topic, ReadHistory
from app.core.database import async_session

logger = logging.getLogger(__name__)


async def get_digest_articles(session: AsyncSession, user: User, limit: int) -> list[Article]:
    """Get new articles for user's subscriptions since last digest."""
    # Get topic IDs user is subscribed to
    subs = await session.execute(
        select(UserSubscription.topic_id).where(UserSubscription.user_id == user.id)
    )
    topic_ids = [row[0] for row in subs.fetchall()]
    if not topic_ids:
        return []

    # Articles in subscribed topics, not yet read, newer than last digest
    query = (
        select(Article)
        .where(Article.topic_id.in_(topic_ids))
        .order_by(Article.published_at.desc())
        .limit(limit)
    )
    if user.last_digest_at:
        query = query.where(Article.published_at > user.last_digest_at)

    result = await session.execute(query)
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
    """Send digest to one user. Returns True if sent."""
    articles = await get_digest_articles(session, user, user.digest_count)
    text = format_digest_message(articles)
    try:
        await bot.send_message(user.tg_id, text, parse_mode="HTML", disable_web_page_preview=True)
        user.last_digest_at = datetime.now(timezone.utc)
        await session.commit()
        return True
    except Exception as e:
        logger.warning(f"Failed to send digest to {user.tg_id}: {e}")
        return False


async def check_and_send_digests(bot: Bot) -> None:
    """Called every minute by APScheduler. Sends digests to users whose time has come."""
    now_utc = datetime.now(timezone.utc)
    current_time = now_utc.strftime("%H:%M")

    async with async_session() as session:
        result = await session.execute(
            select(User).where(User.digest_time == current_time)
        )
        users = result.scalars().all()
        for user in users:
            await send_digest_to_user(bot, user, session)
        if users:
            logger.info(f"Digest sent to {len(users)} users at {current_time}")
