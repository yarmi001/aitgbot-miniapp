from pydantic_settings import BaseSettings
from typing import List


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://user:password@localhost:5432/newsdb"
    telegram_bot_token: str = ""
    telegram_webhook_url: str = ""
    fastapi_host: str = "0.0.0.0"
    fastapi_port: int = 8000
    debug: bool = True
    rss_sources: List[dict] = [[{"url": "https://habr.com/ru/rss/all/all/", "topic_id": 1}, 
                                {"url": "https://lenta.ru/rss/news", "topic_id": 2}]]
    parse_interval: int = 3600

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
