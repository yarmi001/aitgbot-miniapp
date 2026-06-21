import feedparser
from typing import List, Dict
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models import Article
import logging

logger = logging.getLogger(__name__)


class RSSParser:
    def __init__(self, sources: List[str]):
        self.sources = sources

    async def fetch_and_parse(self, session: AsyncSession) -> int:
        """Fetch RSS feeds and save new articles. Returns count of new articles."""
        new_count = 0
        for url in self.sources:
            try:
                feed = feedparser.parse(url)
                for entry in feed.entries:
                    article_url = entry.get("link")
                    if not article_url:
                        continue
                    # Check dedup
                    existing = await session.execute(
                        select(Article).where(Article.url == article_url)
                    )
                    if existing.scalar_one_or_none():
                        continue
                    # Save raw
                    article = Article(
                        url=article_url,
                        title=entry.get("title", "No title"),
                        summary=entry.get("summary", entry.get("description", "")),
                    )
                    session.add(article)
                    new_count += 1
                await session.commit()
                logger.info(f"Processed feed {url}: {new_count} new articles")
            except Exception as e:
                logger.error(f"Error parsing {url}: {e}")
                await session.rollback()
        return new_count
