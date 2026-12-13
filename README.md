# Mail Commander

Telegram-first, consent-based email campaign manager. Python 3.11+, aiogram 3, PostgreSQL, Redis and Celery. No web admin panel is included, as selected by the project owner.

## Current implementation status

This repository currently contains the initial application foundation: configuration, Fernet encryption helpers, SQLAlchemy data models, owner-only Telegram `/start`, Celery bootstrap, Docker Compose services and dependency definitions. Campaign sending is intentionally not enabled. Gmail/Outlook OAuth, SMTP delivery, recipient workflows, migrations, durable scheduling, reports, admin roles, backups and recovery are not yet implemented.

## Run with Docker Compose

1. Copy `.env.example` to `.env`.
2. Set `BOT_TOKEN`, `OWNER_TELEGRAM_ID`, `ENCRYPTION_KEY`, and a strong `POSTGRES_PASSWORD`.
3. Run `docker compose up -d --build`.
4. Check `docker compose ps` and `docker compose logs -f bot`.

Generate a Fernet key:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Keep `.env` and `ENCRYPTION_KEY` outside version control and back them up separately. Losing the encryption key makes stored credentials unrecoverable.

## Deployment

Docker Compose targets Linux VPS. Railway requires separate service definitions for bot, worker, scheduler, PostgreSQL and Redis, with service-specific start commands and persistent managed data services; Compose is not automatically imported as one Railway service.

## Safety requirements

Only send to recipients with documented, valid consent. Suppress unsubscribed and blacklisted addresses before enqueueing. Respect official provider rate limits; do not bypass sending quotas. Never collect an email account's primary password. Use OAuth2, provider app passwords, or dedicated SMTP credentials.

## Development

```bash
pip install -e '.[dev]'
pytest
```
