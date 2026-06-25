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
| openai SDK | 1.35.x (OpenRouter) |
| APScheduler | 3.10.x |
| PostgreSQL | 16 |
| Docker Compose | v2 |

---

## Структура проекта

```
.
├── app/
│   ├── main.py                      # FastAPI app, lifespan (бот + APScheduler)
│   ├── core/
│   │   ├── config.py                # Настройки через pydantic-settings + .env
│   │   ├── database.py              # Async SQLAlchemy engine, session factory
│   │   ├── llm.py                   # OpenRouter клиент, summarize_article()
│   │   └── scheduler.py             # APScheduler: RSS parsing + digest check
│   ├── models/
│   │   └── __init__.py              # ORM-модели всех таблиц
│   ├── routers/
│   │   ├── health.py                # GET /health
│   │   ├── articles.py              # GET /articles/
│   │   ├── api.py                   # REST API для Mini App (/api/*)
│   │   └── schemas.py               # Pydantic схемы ответов
│   ├── services/
│   │   ├── user_service.py          # CRUD пользователей и подписок
│   │   └── digest_service.py        # Сборка и отправка дайджестов
│   ├── parsers/
│   │   ├── rss_parser.py            # feedparser + AI summarization + дедуп
│   │   └── scheduler.py             # (устарело, заменено core/scheduler.py)
│   └── bot/
│       ├── instance.py              # Singleton Bot (get_bot/set_bot)
│       ├── __init__.py              # Bot + Dispatcher + DB middleware
│       ├── handlers.py              # Все команды бота
│       └── states.py                # FSM States для /settings
├── alembic/
│   ├── env.py
│   ├── script.py.mako
│   └── versions/
│       ├── 0001_init_tables.py      # Создаёт все 5 таблиц
│       ├── 0002_seed_topics.py      # Засевает 8 тем
│       └── 0003_user_digest_fields.py  # digest_time, digest_count, last_digest_at
├── alembic.ini
├── docker-compose.yml
├── Dockerfile
├── .dockerignore
├── .gitignore
├── .env.example
└── requirements.txt
```

---

## База данных

### Таблицы

- **users** — `id`, `tg_id`, `settings` (JSON), `digest_time`, `digest_count`, `last_digest_at`
- **topics** — `id`, `name`
- **articles** — `id`, `url`, `title`, `summary`, `topic_id`, `published_at`
- **user_subscriptions** — `user_id` + `topic_id` (M2M)
- **read_history** — `user_id`, `article_id`, `read_at`

### Начальные темы (seed)

Технологии, Наука, Политика, Экономика, Спорт, Культура, Здоровье, Мир

---

## Telegram-бот

| Команда | Описание |
|---------|----------|
| `/start` | Регистрация пользователя в БД |
| `/topics` | Список доступных тем с ID |
| `/subscribe <id>` | Подписаться на тему |
| `/unsubscribe <id>` | Отписаться от темы |
| `/mysubs` | Список своих подписок |
| `/digest` | Получить дайджест прямо сейчас |
| `/latest` | Последние 5 статей без фильтра |
| `/search <запрос>` | Поиск по заголовку и summary (ILIKE) |
| `/settings` | Настройка времени и количества статей (FSM) |
| `/cancel` | Отмена текущего FSM-диалога |

---

## REST API для Mini App

Все эндпоинты требуют заголовок `X-Telegram-Id: <tg_id>`.

| Метод | Путь | Описание |
|-------|------|----------|
| GET | `/health` | Проверка состояния |
| GET | `/articles/` | Список всех статей (param: `limit`) |
| GET | `/api/feed` | Лента по подпискам пользователя (params: `limit`, `offset`) |
| GET | `/api/topics` | Все доступные темы |
| GET | `/api/subscriptions` | Подписки текущего пользователя |
| POST | `/api/subscriptions` | Подписаться `{"topic_id": N}` |
| DELETE | `/api/subscriptions/{topic_id}` | Отписаться |
| GET | `/api/settings` | Настройки дайджеста |
| PUT | `/api/settings` | Обновить `digest_time`, `digest_count` |
| GET | `/api/stats` | Статистика: прочитано, топ темы |

---

## AI Суммаризация

При парсинге каждой новой статьи (если задан `OPENROUTER_API_KEY`):
1. Текст отправляется в LLM через OpenRouter API
2. LLM возвращает `summary` (2–3 предложения) и `topic` (категория)
3. Статья сохраняется с готовым summary и привязкой к теме

Без ключа — сохраняется первые 500 символов raw-текста.

---

## Фоновые задачи (APScheduler)

| Задача | Расписание |
|--------|-----------|
| RSS парсинг | Каждые `PARSE_INTERVAL` секунд (по умолчанию 3600) |
| Проверка дайджестов | Каждую минуту — рассылка пользователям у которых наступило `digest_time` |

---

## Быстрый старт

```bash
# 1. Скопировать и заполнить .env
cp .env.example .env
# Вставить TELEGRAM_BOT_TOKEN и OPENROUTER_API_KEY

# 2. Поднять контейнеры
docker compose up --build

# 3. Применить миграции
docker compose exec app alembic upgrade head
```

---

## Переменные окружения (.env)

| Переменная | Описание |
|------------|----------|
| `DATABASE_URL` | Строка подключения asyncpg |
| `POSTGRES_USER` | Пользователь PostgreSQL |
| `POSTGRES_PASSWORD` | Пароль PostgreSQL |
| `POSTGRES_DB` | Имя базы данных |
| `TELEGRAM_BOT_TOKEN` | Токен бота от @BotFather |
| `TELEGRAM_WEBHOOK_URL` | URL вебхука (для prod) |
| `DEBUG` | Режим отладки (true/false) |
| `RSS_SOURCES` | JSON-массив URL источников |
| `PARSE_INTERVAL` | Интервал парсинга в секундах |
| `OPENROUTER_API_KEY` | API ключ OpenRouter |
| `OPENROUTER_MODEL` | Модель (по умолчанию `mistralai/mistral-7b-instruct`) |
