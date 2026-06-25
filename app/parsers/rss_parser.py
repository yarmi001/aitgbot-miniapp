import logging
import feedparser
from datetime import datetime, timezone
from typing import List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models import Article, Topic
from app.core.config import settings
from app.core.llm import summarize_article

logger = logging.getLogger(__name__)


def _parse_published_at(entry) -> datetime:
    """Parse entry.published_parsed to UTC datetime, fallback to now()."""
    try:
        if hasattr(entry, "published_parsed") and entry.published_parsed:
            return datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
    except Exception:
        pass
    return datetime.now(timezone.utc)


class RSSParser:
    def __init__(self, sources: List[str]):
        self.sources = sources

    async def _fetch_feed(self, url: str) -> str:
        """Fetch RSS URL content asynchronously via aiohttp."""
        import aiohttp
        async with aiohttp.ClientSession() as session:
            async with session.get(url, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                return await resp.text()

    async def _get_topic_id(self, session: AsyncSession, name: str | None) -> int | None:
        if not name:
            return None
        result = await session.execute(select(Topic).where(Topic.name == name))
        topic = result.scalar_one_or_none()
        return topic.id if topic else None

    async def fetch_and_parse(self, session: AsyncSession) -> int:
        """Fetch RSS feeds, AI-summarize, save new articles. Returns total new count."""
        total_new = 0
        use_ai = bool(settings.openrouter_api_key)

        for url in self.sources:
            try:
                # Async fetch
                raw_content = await self._fetch_feed(url)
                feed = feedparser.parse(raw_content)

                # Collect all URLs from this feed
                entries_by_url = {}
                for entry in feed.entries:
                    link = entry.get("link")
                    if link:
                        entries_by_url[link] = entry

                if not entries_by_url:
                    continue

                # Batch dedup: one query for all URLs
                existing = await session.execute(
                    select(Article.url).where(Article.url.in_(entries_by_url.keys()))
                )
                existing_urls = {row[0] for row in existing.fetchall()}

                new_urls = [u for u in entries_by_url if u not in existing_urls]
                feed_new = 0

                for article_url in new_urls:
                    entry = entries_by_url[article_url]
                    title = entry.get("title", "No title")
                    raw_text = entry.get("summary", entry.get("description", ""))
                    published_at = _parse_published_at(entry)

                    # AI summarization
                    if use_ai and raw_text:
                        summary, topic_name = await summarize_article(title, raw_text)
                    else:
                        summary = raw_text[:500]
                        topic_name = None

                    topic_id = await self._get_topic_id(session, topic_name)

                    article = Article(
                        url=article_url,
                        title=title,
                        summary=summary,
                        topic_id=topic_id,
                        published_at=published_at,
                    )
                    session.add(article)
                    feed_new += 1

                await session.commit()
                total_new += feed_new
                logger.info(f"Feed {url}: {feed_new} new articles saved (AI={'on' if use_ai else 'off'})")

            except Exception as e:
                logger.error(f"Error processing feed {url}: {e}")
                await session.rollback()

        return total_new
