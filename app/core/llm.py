from openai import AsyncOpenAI
from app.core.config import settings
import logging

logger = logging.getLogger(__name__)

_client: AsyncOpenAI | None = None


def get_llm_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(
            api_key=settings.openrouter_api_key,
            base_url="https://openrouter.ai/api/v1",
        )
    return _client


async def summarize_article(title: str, raw_text: str) -> tuple[str, str | None]:
    """
    Returns (summary, topic_tag).
    summary — 2-3 sentences.
    topic_tag — one of the known topic names or None.
    """
    client = get_llm_client()
    prompt = (
        "Ты редактор новостного агрегатора. "
        "Тебе дан заголовок и текст статьи. "
        "Верни JSON с двумя полями:\n"
        '  "summary": краткое изложение статьи на русском языке, 2-3 предложения,\n'
        '  "topic": одна категория из списка: '
        "Технологии, Наука, Политика, Экономика, Спорт, Культура, Здоровье, Мир. "
        "Если не подходит ни одна — верни null.\n\n"
        f"Заголовок: {title}\n\n"
        f"Текст: {raw_text[:3000]}"
    )

    try:
        response = await client.chat.completions.create(
            model=settings.openrouter_model,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
            max_tokens=300,
            temperature=0.3,
        )
        import json
        data = json.loads(response.choices[0].message.content)
        summary = data.get("summary", "")
        topic = data.get("topic") or None
        return summary, topic
    except Exception as e:
        logger.warning(f"LLM summarization failed for '{title}': {e}")
        return raw_text[:500], None
