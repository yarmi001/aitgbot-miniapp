# AI TG Bot + MiniApp Backend Foundation

## Stack
- Python 3.14
- FastAPI + aiogram 3.x
- SQLAlchemy async + PostgreSQL (asyncpg)
- Alembic
- feedparser for RSS

## Setup

1. Copy `.env.example` to `.env` and fill values.
2. `docker compose up --build`
3. Bot commands: /start, /topics, /subscribe, /unsubscribe, /mysubs
4. Endpoints: /health, /articles

## Next steps
- Add Alembic revision for models
- Implement full subscribe logic + topics seed
- Webhook setup for bot
- Add more parsers / AI summarization

## Tables
- users, topics, articles, user_subscriptions, read_history
