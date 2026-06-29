# AI News Telegram Bot + Mini App

Telegram-бот, который по расписанию собирает новости из RSS, прогоняет каждую
статью через LLM (OpenRouter), назначает ей тему и шлёт пользователю дайджест в
указанное время. Управление подписками, время доставки и статистика читаются из
встроенного Telegram Mini App.

---

## Стек

| Слой | Технология |
|------|-----------|
| Backend | FastAPI 0.115, Python 3.13 |
| Бот | aiogram 3.13 (polling) |
| ORM + миграции | SQLAlchemy 2.0 async, Alembic |
| БД | PostgreSQL 16 / SQLite (для тестов) |
| LLM | OpenRouter (OpenAI-совместимый API) |
| Async HTTP | aiohttp |
| Планировщик | APScheduler |
| Парсинг RSS | feedparser |
| **Mini App** | **React 18 + Vite + TailwindCSS** |
| Тесты | pytest, pytest-asyncio, httpx |

---

## Архитектура

```
┌─────────────────┐    poll    ┌───────────────────┐
│  Telegram Bot   │ ─────────► │   FastAPI (app/)  │
│   (aiogram)     │            │                   │
└─────────────────┘            │  ┌─ routers ─────┐ │
                               │  │   /health     │ │ ◄── SELECT 1 (real ping)
┌─────────────────┐  initData  │  │   /articles   │ │
│  Mini App       │ ─────────► │  │   /api/*      │ │ ◄── HMAC-SHA256 verified
│ (React/Tailwind)│ + REST     │  └───────────────┘ │
└────────┬────────┘            │  ┌─ services ────┐ │
         │ Web App SDK         │  │ users, digest │ │
         └──────────────────►  │  └───────────────┘ │

         RSS feeds          ┌───── parsers ─────────┐
  ──► aiohttp + feedparser ──► topics + summary     ─┘
                              │
                              ▼
                     ┌──────────────────┐
                     │   PostgreSQL 16  │
                     └──────────────────┘

Background tasks (APScheduler):
 • RSS parse every PARSE_INTERVAL seconds
 • Digest check every minute (per-user send if digest_time matches)
```

### Секции компонентов

- `app/core/telegram_auth.py` — HMAC-SHA256 валидация Telegram `initData`. **Без неё ни один `/api/*` запрос не выполнится.**
- `app/core/llm.py` — клиент OpenRouter (через `AsyncOpenAI(base_url=...)`), JSON-mode с fallback на regex при сбое парсинга JSON.
- `app/parsers/rss_parser.py` — async HTTP, пакетная дедуп-выборка (1 запрос на все URL фида), нормализация темы через локальный `topic_map`, разделение `aiohttp.ClientSession` по фидам для устойчивости к падению сети.
- `app/services/digest_service.py` — рассылка дайджестов с per-user изоляцией в `try/except`, пустые дайджесты НЕ отправляются и НЕ двигают `last_digest_at`.
- `app/core/scheduler.py` — APScheduler с подписчиком `EVENT_JOB_ERROR` для фонового мониторинга.
- `app/main.py` — lifespan с `except`-обёрткой вокруг каждой фоновой задачи: падение одной не убивает весь app.
- `miniapp/` — Vite + React, в одну страницу, 4 вкладки (Лента/Подписки/Настройки/Статистика). Запросы идут с `Authorization: tma <initData>`.

---

## Запуск (2 шага)

### 1. Подготовка `.env`

```bash
cp .env.example .env
# Открыть .env и подставить:
#   TELEGRAM_BOT_TOKEN     — от @BotFather
#   MINIAPP_URL            — абсолютный URL опубликованной Mini App
#   OPENROUTER_API_KEY     — оставить пустым, если AI не нужен
```

### 2. Подъём через Docker Compose

```bash
docker compose up --build
```

Что произойдёт:
1. Поднимется PostgreSQL (`postgres_data` volume).
2. Multi-stage Dockerfile: сначала собирается Mini App (`npm ci && npm run build`), затем backend ставит зависимости из `requirements.txt`.
3. Перед `uvicorn` команда `alembic upgrade head` применит все миграции (создаст таблицы, засеет 8 тем, переведёт рассылку в opt-in).
4. Backend стартует на `http://localhost:8000`. Mini App доступна на `/miniapp/`.

End-point summary:
- `GET  http://localhost:8000/health`        — health-check + ping Postgres
- `GET  http://localhost:8000/api/feed`     — ваша лента (требуется initData)
- `GET  http://localhost:8000/miniapp/`     — статически собранное Mini App

В Telegram: откройте бот → `/start` → кнопка **«Открыть Mini App»** появится, как только заполнен `MINIAPP_URL` в `.env`.

---

## Локальная разработка

```bash
# Backend в одном терминале (с автоперезагрузкой)
docker compose up db -d
poetry install  # или pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload

# Mini App в другом терминале (с HMR)
cd miniapp
npm install
npm run dev  # http://localhost:5173
```

Vite dev-server делает запросы в `/api/*` напрямую к FastAPI; CORS для
`localhost:5173` уже открыт в `app/main.py`.

### HTTPS-туннель для локальной разработки

Telegram WebApp требует **HTTPS** на URL кнопки. Для локальной отладки удобнее
всего бесплатный SSH-туннель **localhost.run** — без аккаунта и без домена на
каждый рестарт:

```bash
# В отдельном терминале docker compose должен быть запущен:
ssh -R 80:localhost:8000 nokey@localhost.run
# → "your tunnel is live at: https://xxxx.loca.lt"
```

Положи полученный HTTPS URL в `.env` и перезапусти приложение:

```bash
# .env
MINIAPP_URL=https://xxxx.loca.lt/miniapp/

docker compose restart app
```

Дымовой тест туннеля:
```bash
curl -sI -m 5 https://xxxx.loca.lt/health      # должен быть 200
curl -sI -m 5 https://xxxx.loca.lt/miniapp/    # должен быть 200
```

### Прод-деплой с одной точки

Для опубликованного по HTTPS домена выставите:
```bash
MINIAPP_URL=https://your-domain.com/miniapp/
PUBLIC_BASE_URL=https://your-domain.com  # или telegram-web-app-fqdn
```

Telegram мини-апп должен загружаться через HTTPS. Cloudflare Tunnel или
nginx-reverse-proxy вполне подходят.

---

## Тестирование

```bash
PYTHONPATH=. pytest          # 44 теста (5 файлов, ≈2 секунды)
PYTHONPATH=. pytest -m "asyncio"   # только async
PYTHONPATH=. pytest tests/test_auth_wire.py -v  # wire-format regression
```

Покрывает:
- `tests/test_auth.py` (10) — внутренний HMAC-SHA256 round-trip: tamper, expiry, unicode имена, отсутствие полей, лимит max_age.
- `tests/test_auth_wire.py` (7) — **регрессионные тесты для wire-формата Telegram**. Генерируют payload строго как `Telegram.WebApp.initData` (URL-encoded, JSON без пробелов, sort-by-key) и проверяют что валидатор принимает такие строки. Защищают от повторения бага с `parse_qsl` который декодировал значения до HMAC.
- `tests/test_user_service.py` (5) — `get_or_create_user`, subscribe/unsubscribe, sort by name, idempotency.
- `tests/test_digest.py` (6) — фильтр по `last_digest_at`, skip-empty (не двигает timestamp), rollback при сбое `send_message`.
- `tests/test_rss_parser.py` (6) — mocked aiohttp через `_do_fetch` патч, batch dedup, AI on/off, case-insensitive теми, устойчивость к падению одного фида.
- `tests/test_api.py` (11) — auth boundary (401 на мусорный initData), `selectinload`, pagination, `/api/reads` идемпотентность, `/api/stats` после прочтения.

Тесты используют SQLite в `:memory:`, не требуют запущенного Postgres.

### Про "wire-format" тесты

Тест `test_auth_wire.py` явно воспроизводит поведение Telegram WebApp SDK
на стороне клиента: значения URL-encoded, JSON без пробелов
(`separators=(',', ':')`), пары отсортированы по ключу. Без них внутренний
тест `sign_init_data` + `validate_init_data` мог использовать декодированные
значения, обе ошибки компенсировали друг друга, и self-test проходил — а
реальный Telegram трафик возвращал 401. Эти тесты фиксируют контракт.

---

## Структура проекта

```
.
├── app/
│   ├── main.py                          # FastAPI entry + CORS + lifespan + Mini App static mount
│   ├── core/
│   │   ├── config.py                    # pydantic-settings (.env)
│   │   ├── database.py                  # async SQLAlchemy engine
│   │   ├── telegram_auth.py             # HMAC-SHA256 validation of initData
│   │   ├── llm.py                       # OpenRouter client + summarize_article()
│   │   └── scheduler.py                 # APScheduler with error listener
│   ├── models/__init__.py               # All ORM tables (tg_id BigInt, JSON, etc.)
│   ├── routers/
│   │   ├── health.py                    # SELECT 1 health-check
│   │   ├── articles.py                  # Admin feed
│   │   ├── api.py                       # /api/* REST API (all auth-protected)
│   │   └── schemas.py                   # Pydantic response models
│   ├── services/
│   │   ├── user_service.py
│   │   └── digest_service.py            # per-user error isolation
│   ├── parsers/rss_parser.py            # aiohttp + feedparser + batch dedup
│   └── bot/
│       ├── instance.py, __init__.py, handlers.py, states.py
├── miniapp/                             # React 18 + Vite + Tailwind
│   ├── src/
│   │   ├── main.tsx, App.tsx, api.ts, index.css, types.ts, App.css
│   ├── public/
│   ├── package.json, vite.config.ts, tsconfig.json, tailwind.config.js
│   └── index.html
├── alembic/
│   ├── env.py, script.py.mako
│   └── versions/
│       ├── 0001_init_tables.py          # tg_id = BigInteger
│       ├── 0002_seed_topics.py
│       ├── 0003_user_digest_fields.py
│       └── 0004_digest_opt_in.py        # digest time NULL by default
├── tests/
│   ├── conftest.py                      # SQLite + isolated DB per test
│   ├── test_auth.py                     # HMAC round-trip, tamper, expiry
│   ├── test_auth_wire.py                # URL-encoded wire-format regression (real Telegram shape)
│   ├── test_api.py / test_user_service.py / test_digest.py / test_rss_parser.py
├── Dockerfile                           # Multi-stage: builds Mini App, then backend
├── docker-compose.yml                   # db + app services
├── pyproject.toml                       # pytest config
└── README.md
```

---

## Что умеет бот

| Команда | Описание |
|---------|----------|
| `/start` | Регистрация + кнопка «Открыть Mini App» |
| `/topics` | Список всех тем (с кнопкой Mini App) |
| `/subscribe <id>` / `/unsubscribe <id>` | Подписка |
| `/mysubs` | Мои подписки |
| `/digest` | Дайджест по требованию (только если есть новое) |
| `/latest` | Последние 5 статей с темами |
| `/search <запрос>` | Поиск по ILIKE (title+summary) |
| `/settings` | FSM-диалог: HH:MM UTC + кол-во (1–50) |
| `/cancel` | Отмена FSM |

---

## REST API для Mini App

Все эндпоинты ниже требуют авторизацию (один из вариантов):
- `Authorization: tma <initData>` — реальный путь из Telegram WebApp SDK
- `Authorization: tma <initData>` через `X-Telegram-Init-Data` — то же самое

В **dev** (`DEBUG=true`) дополнительно работает заголовок `X-Telegram-Id` для удобства cURL/postman — но в production он отключен (см. `app/routers/api.py:get_current_user`).

| Метод | Путь | Описание |
|-------|------|----------|
| GET | `/health` | Health-check БД + статуса |
| GET | `/articles/` | Все статьи (для отладки) |
| GET | `/api/feed?limit&offset` | Лента по подпискам |
| GET | `/api/topics` | Темы |
| GET | `/api/subscriptions` | Подписки |
| POST | `/api/subscriptions` | Подписаться |
| DELETE | `/api/subscriptions/{topic_id}` | Отписаться |
| GET | `/api/settings` | Настройки рассылки |
| PUT | `/api/settings` | Изменить `digest_time`, `digest_count` |
| POST | `/api/reads` | Отметить статью прочитанной (идемпотентно) |
| GET | `/api/stats` | Прочитано + топ темы |

Безопасность:
- Все `/api/*` проверяют HMAC-SHA256 подпись `initData` относительно токена бота.
- Внешний ползователь не получит чужих подписок/настроек.

---

## Как скопировать и запустить за 2 минуты

```bash
git clone <repo>
cd aitgbot+miniapp
cp .env.example .env
# открой .env, вставь TELEGRAM_BOT_TOKEN (и, опционально, OPENROUTER_API_KEY)
# (опционально) впиши MINIAPP_URL=https://your-public-domain.com/miniapp/

docker compose up --build
```

Бот запустится в Telegram (если указали токен), Mini App отдастся из `/miniapp/`,
осталось настроить публичный HTTPS-домен для реального доступа Web App SDK.
