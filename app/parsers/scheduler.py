import asyncio
import logging
from app.core.config import settings
from app.core.database import async_session
from app.parsers.rss_parser import RSSParser

logger = logging.getLogger(__name__)


async def run_parser_loop():
    """Periodically fetch RSS sources and store new articles."""
    parser = RSSParser(settings.rss_sources)
    while True:
        try:
            async with async_session() as session:
                count = await parser.fetch_and_parse(session)
                logger.info(f"Parser run complete: {count} new articles saved")
        except Exception as e:
            logger.error(f"Parser loop error: {e}")
        await asyncio.sleep(settings.parse_interval)
