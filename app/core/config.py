from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List


class Settings(BaseSettings):
    database_url: str = "postgresql+asyncpg://user:password@localhost:5432/newsdb"
    postgres_user: str = "user"
    postgres_password: str = "password"
    postgres_db: str = "newsdb"
    telegram_bot_token: str = ""
    telegram_webhook_url: str = ""
    fastapi_host: str = "0.0.0.0"
    fastapi_port: int = 8000
    debug: bool = True
    rss_sources: List[str] = [
        "https://habr.com/ru/rss/all/all/",
        "https://lenta.ru/rss/news",
        "https://www.vedomosti.ru/rss/news",
    ]
    parse_interval: int = 3600
    # OpenRouter
    openrouter_api_key: str = ""
    openrouter_model: str = "openrouter/free"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
    )


settings = Settings()
