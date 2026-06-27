# AI TG Bot + MiniApp — Backend

## Стек

| Компонент | Версия |
|-----------|--------|
| Python | 3.13 |
| FastAPI | 0.115.x |
| aiogram | 3.13.x |
| SQLAlchemy (async) | 2.0.x |
| Alembic | 1.13.x |
| asyncpg | ≥0.30.0 |
| feedparser | 6.0.x |
| aiohttp | 3.10.x |
| openai SDK | ≥1.52 (OpenRouter) |
| APScheduler | 3.10.x |
| PostgreSQL | 16 |
| Docker Compose | v2 |

---

## Структура проекта

```
.
├── app/
│   ├── main.py                       # FastAPI app, lifespan (бот + APScheduler + auto-migrations)
│   ├── core/
│   │   ├── config.py                 # pydantic-settings (.env)
│   │   ├── database.py               # Async SQLAlchemy engine/session
│   │   ├── llm.py                    # OpenRouter client, summarize_article()
│   │   └── scheduler.py              # APScheduler: RSS parsing + digest check
│   ├── models/__init__.py            # ORM-модели всех таблиц
│   ├── routers/
│   │   ├── health.py                 # GET /health (проверяет БД)
│   │   ├── articles.py               # GET /articles/ (response_model, pagination, eager topic)
│   │   ├── api.py                    # REST API для Mini App (/api/*)
│   │   └── schemas.py                # Pydantic-схемы
│   ├── services/
│   │   ├── user_service.py           # CRUD пользователей и подписок
│   │   └── digest_service.py         # Сборка и отправка дайджестов (per-user isolation)
│   ├── parsers/
│   │   └── rss_parser.py             # feedparser + AI + batch dedup + UTC published_at
│   └── bot/
│       ├── instance.py               # Singleton Bot
│       ├── __init__.py               # Bot + Dispatcher + DB middleware (rollback on error)
│       ├── handlers.py               # Команды бота (eager topic loading)
│       └── states.py                 # FSM States для /settings
├── alembic/
│   ├── env.py / script.py.mako
│   └── versions/
│       ├── 0001_init_tables.py       # Базовые таблицы (tg_id — BigInteger)
│       ├── 0002_seed_topics.py       # 8 начальных тем
│       ├── 0003_user_digest_fields.py  # digest_time/count/last_digest_at
│       └── 0004_digest_opt_in.py     # drop server_default 09:00, NULL for existing
├── alembic.ini
├── docker-compose.yml                # app: alembic upgrade head && uvicorn
├── Dockerfile
└── requirements.txt
```

---

## База данных

- **users** — `id`, `tg_id` (BigInteger), `settings`, `digest_time`, `digest_count`, `last_digest_at`
- **topics** — `id`, `name`
- **articles** — `id`, `url` (unique), `title`, `summary`, `topic_id`, `published_at`
- **user_subscriptions** — `user_id` + `topic_id` (M2M)
- **read_history** — `user_id`, `article_id`, `read_at` (заполняется из Mini App на этапе 3)

Начальные темы: Технологии, Наука, Политика, Экономика, Спорт, Культура, Здоровье, Мир.

`digest_time` хранит `NULL` пока пользователь не настроил рассылку через `/settings` — дайджесты рассылаются только по явному согласию.

---

## Telegram-бот

| Команда | Описание |
|---------|----------|
| `/start` | Регистрация пользователя |
| `/topics` | Список тем |
| `/subscribe <id>` | Подписаться на тему |
| `/unsubscribe <id>` | Отписаться от темы |
| `/mysubs` | Список подписок |
| `/digest` | Получить дайджест прямо сейчас |
| `/latest` | Последние 5 статей |
| `/search <запрос>` | Поиск (ILIKE по title + summary) |
| `/settings` | FSM-диалог: время доставки + кол-во статей (1–50) |
| `/cancel` | Отмена FSM |

---

## REST API для Mini App

Все эндпоинты требуют заголовок `X-Telegram-Id: <tg_id>`. **Безопасность**: чтение и запись через `get_authenticated_user` — пользователь ДОЛЖЕН существовать (создаётся через `/start` в боте). Поведение для Mini App на этапе 3 — валидация Telegram `initData` (HMAC-SHA256 по токену бота).

| Метод | Путь | Описание |
|-------|------|----------|
| GET | `/health` | Healthcheck (проверяет SELECT 1) |
| GET | `/articles/` | Все статьи (`limit`, `offset`) |
| GET | `/api/feed` | Лента по подпискам (`limit`, `offset`) |
| GET | `/api/topics` | Все темы |
| GET | `/api/subscriptions` | Подписки |
| POST | `/api/subscriptions` | Подписаться `{"topic_id": N}` |
| DELETE | `/api/subscriptions/{topic_id}` | Отписаться |
| GET | `/api/settings` | Настройки |
| PUT | `/api/settings` | Обновить `digest_time`, `digest_count` |
| GET | `/api/stats` | Заготовка этапа 3 (`stage3_ready=false`) — `read_history` пока не заполняется |

---

## AI Суммаризация

Если задан `OPENROUTER_API_KEY`, при парсинге статья прогоняется через LLM (OpenRouter), возвращающую `summary` (2–3 предложения) и `topic`. Тема нормализуется через кейс-инсенситивное сравнение с БД, перед каждым прогоном парсер загружает все темы одним запросом.

Если ключ пустой — используется fallback: первые 500 символов сырого текста, `topic_id` остаётся `NULL`.

---

## Фоновые задачи (APScheduler)

| Задача | Расписание |
|--------|-----------|
| RSS парсинг | Каждые `PARSE_INTERVAL` секунд |
| Проверка дайджестов | Каждую минуту — пользователям у которых `digest_time == now(UTC).HH:MM` |

Каждый пользователь изолирован в `try/except` — одно падение не ломает рассылку остальным. Пустые дайджесты не отправляются и не двигают `last_digest_at`.

---

## Быстрый старт

```bash
cp .env.example .env
# вставить TELEGRAM_BOT_TOKEN и (опционально) OPENROUTER_API_KEY
docker compose up --build
```

Миграции применяются автоматически перед запуском uvicorn (см. `command` в `docker-compose.yml`).

---

## Переменные окружения

| Переменная | Описание |
|------------|----------|
| `DATABASE_URL` | Строка `postgresql+asyncpg://` |
| `POSTGRES_USER` / `PASSWORD` / `DB` | Параметры PostgreSQL |
| `TELEGRAM_BOT_TOKEN` | Токен от @BotFather |
| `DEBUG` | Режим SQLAlchemy echo (`true`/`false`) |
| `RSS_SOURCES` | JSON-массив URL источников |
| `PARSE_INTERVAL` | Интервал парсинга в секундах |
| `OPENROUTER_API_KEY` | OpenRouter API ключ (пусто — AI выключен) |
| `OPENROUTER_MODEL` | Модель (по умолчанию `mistralai/mistral-7b-instruct:free`) |
