import feedparser
import logging
from typing import List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models import Article, Topic
from app.core.config import settings
from app.core.llm import summarize_article

logger = logging.getLogger(__name__)


class RSSParser:
    def __init__(self, sources: List[str]):
        self.sources = sources

    async def _get_or_none_topic(self, session: AsyncSession, name: str | None) -> int | None:
        """Look up topic_id by name, return None if not found."""
        if not name:
            return None
        result = await session.execute(select(Topic).where(Topic.name == name))
        topic = result.scalar_one_or_none()
        return topic.id if topic else None

    async def fetch_and_parse(self, session: AsyncSession) -> int:
        """Fetch RSS feeds, AI-summarize, and save new articles. Returns count of new articles."""
        new_count = 0
        use_ai = bool(settings.openrouter_api_key)

        for url in self.sources:
            source_new = 0
            try:
                feed = feedparser.parse(url)
                for entry in feed.entries:
                    article_url = entry.get("link")
                    if not article_url:
                        continue

                    # Deduplication by URL
                    existing = await session.execute(
                        select(Article).where(Article.url == article_url)
                    )
                    if existing.scalar_one_or_none():
                        continue

                    title = entry.get("title", "No title")
                    raw_text = entry.get("summary", entry.get("description", ""))

                    # AI summarization
                    if use_ai and raw_text:
                        summary, topic_name = await summarize_article(title, raw_text)
                    else:
                        summary = raw_text[:500]
                        topic_name = None

                    topic_id = await self._get_or_none_topic(session, topic_name)

                    article = Article(
                        url=article_url,
                        title=title,
                        summary=summary,
                        topic_id=topic_id,
                    )
                    session.add(article)
                    source_new += 1

                await session.commit()
                new_count += source_new
                logger.info(f"Processed feed {url}: {source_new} new articles (AI={'on' if use_ai else 'off'})")
            except Exception as e:
                logger.error(f"Error parsing {url}: {e}")
                await session.rollback()

        return new_count
