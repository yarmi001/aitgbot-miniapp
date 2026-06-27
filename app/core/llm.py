import json
import logging
import re
from openai import AsyncOpenAI
from app.core.config import settings

logger = logging.getLogger(__name__)

_client: AsyncOpenAI | None = None


def get_llm_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(
            api_key=settings.openrouter_api_key,
            base_url="https://openrouter.ai/api/v1",
            default_headers={
                "HTTP-Referer": "https://github.com/aitgbot-miniapp",
                "X-Title": "AI TG News Bot",
            },
        )
    return _client


def _extract_json(text: str) -> dict:
    """Extract JSON from LLM response, handling markdown code blocks."""
    # Strip ```json ... ``` wrappers if present
    match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if match:
        text = match.group(1)
    # Find first {...} block
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        return json.loads(match.group())
    raise ValueError(f"No JSON found in: {text[:200]}")


async def summarize_article(
    title: str,
    raw_text: str,
    valid_topics: str = "",
) -> tuple[str, str | None]:
    """
    Returns (summary, topic_label).
    summary — 2-3 sentences in Russian.
    topic_label — one of valid_topics (case-insensitive), arbitrary string, or None.
    Falls back to raw_text[:500] on any error.
    """
    if not settings.openrouter_api_key:
        return raw_text[:500], None

    client = get_llm_client()
    topics_line = (
        f"Выбери ровно одну тему из этого списка: {valid_topics}. "
        "Если ни одна не подходит — null."
        if valid_topics
        else "Если можешь, укажи тему одним словом (например: Технологии, Наука, Политика). Иначе null."
    )
    prompt = (
        "Ты редактор новостного агрегатора. "
        "Тебе дан заголовок и текст статьи. "
        "Верни строго JSON с двумя полями:\n"
        '  "summary": краткое изложение на русском, 2-3 предложения,\n'
        f'  "topic": {topics_line}\n\n'
        f"Заголовок: {title}\n\n"
        f"Текст: {raw_text[:3000]}\n\n"
        "Ответ ТОЛЬКО JSON, никаких пояснений:"
    )

    try:
        response = await client.chat.completions.create(
            model=settings.openrouter_model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=300,
            temperature=0.3,
        )
        content = response.choices[0].message.content or ""
        data = _extract_json(content)
        summary = str(data.get("summary") or raw_text[:500])
        topic = data.get("topic") or None
        if isinstance(topic, str):
            topic = topic.strip() or None
        return summary, topic
    except Exception as e:
        logger.warning(f"LLM summarization failed for '{title}': {e}")
        return raw_text[:500], None
