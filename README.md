# AI TG Bot + MiniApp — Backend Foundation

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
| PostgreSQL | 16 |
| Docker Compose | v2 |

---

## Структура проекта

```
.
├── app/
│   ├── main.py                  # FastAPI app, lifespan (бот + RSS планировщик)
│   ├── core/
│   │   ├── config.py            # Настройки через pydantic-settings + .env
│   │   └── database.py          # Async SQLAlchemy engine, session factory
│   ├── models/
│   │   └── __init__.py          # ORM-модели: User, Topic, Article,
│   │                            #   UserSubscription, ReadHistory
│   ├── routers/
│   │   ├── health.py            # GET /health
│   │   └── articles.py          # GET /articles/
│   ├── services/
│   │   └── user_service.py      # Логика: get_or_create, subscribe,
│   │                            #   unsubscribe, get_user_subscriptions
│   ├── parsers/
│   │   ├── rss_parser.py        # feedparser + дедупликация по URL
│   │   └── scheduler.py         # asyncio-цикл, запускается каждые PARSE_INTERVAL сек
│   └── bot/
│       ├── __init__.py          # Bot + Dispatcher + DB middleware (сессия в хендлер)
│       └── handlers.py          # Команды: /start /topics /subscribe /unsubscribe /mysubs
├── alembic/
│   ├── env.py                   # Async Alembic env с инжектом DATABASE_URL
│   ├── script.py.mako
│   └── versions/
│       ├── 0001_init_tables.py  # Создаёт таблицы: users, topics, articles,
│       │                        #   user_subscriptions, read_history
│       └── 0002_seed_topics.py  # Засевает 8 начальных тем
├── alembic.ini
├── docker-compose.yml           # Сервисы: app + db (PostgreSQL 16)
├── Dockerfile                   # python:3.13-slim
├── .dockerignore
├── .gitignore
├── .env.example
└── requirements.txt
```

---

## База данных

### Таблицы

- **users** — `id`, `tg_id` (unique), `settings` (JSON)
- **topics** — `id`, `name` (unique)
- **articles** — `id`, `url` (unique), `title`, `summary`, `topic_id`, `published_at`
- **user_subscriptions** — `user_id` + `topic_id` (unique pair, M2M)
- **read_history** — `user_id`, `article_id`, `read_at` (для статистики Mini App)

### Начальные темы (seed)

Технологии, Наука, Политика, Экономика, Спорт, Культура, Здоровье, Мир

---

## API

| Метод | Путь | Описание |
|-------|------|----------|
| GET | `/health` | Проверка состояния сервиса |
| GET | `/articles/` | Список статей (параметр `limit`, по умолчанию 20) |

---

## Telegram-бот

| Команда | Описание |
|---------|----------|
| `/start` | Регистрация пользователя в БД |
| `/topics` | Список доступных тем с ID |
| `/subscribe <id>` | Подписаться на тему |
| `/unsubscribe <id>` | Отписаться от темы |
| `/mysubs` | Список своих подписок |

---

## RSS-парсер

Парсит 3 источника по умолчанию:
- `https://habr.com/ru/rss/all/all/`
- `https://lenta.ru/rss/news`
- `https://www.vedomosti.ru/rss/news`

Логика: скачать → проверить URL в БД → если нет, сохранить сырой текст. Запускается автоматически при старте приложения каждые `PARSE_INTERVAL` секунд (по умолчанию 3600).

---

## Быстрый старт

```bash
# 1. Скопировать и заполнить .env
cp .env.example .env
# Вставить TELEGRAM_BOT_TOKEN

# 2. Поднять контейнеры
docker compose up --build

# 3. Применить миграции (в другом терминале)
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
