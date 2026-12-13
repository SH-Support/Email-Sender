# Mail Commander

Telegram-first email campaign manager built with Python 3.11+, aiogram 3, PostgreSQL, Redis and Celery. There is no web admin panel; management is through the Telegram bot.

## Implemented foundation

- Owner-only Telegram entry and Persian management menus.
- PostgreSQL models and Alembic initial migration.
- Encrypted SMTP credential storage using Fernet.
- SMTP connection/authentication check before saving an account.
- Manual recipient registration with a required consent source.
- CSV import that accepts only rows explicitly marked as consented and containing a consent source; unsubscribed records are not silently reactivated by CSV import.
- Recipient CSV export.
- Campaign draft wizard and campaign listing.
- Email template creation and listing.
- Audit events for key recipient, account and campaign operations.
- Docker Compose services for PostgreSQL, Redis, bot, Celery worker, scheduler, migrations and periodic SQL+JSON backups.
- Backup retention and owner Telegram notification/delivery.
- Install, update and SQL restore scripts.
- GitHub Actions compile and test workflow.

## Important: sending status

Campaign creation currently saves drafts only. Bulk campaign delivery, campaign approval/queueing, Gmail/Outlook OAuth2, provider-specific quota discovery, unsubscribe HTTP endpoint, advanced analytics, admin roles, recurring schedules and production-grade recovery are not yet complete. No bulk email is sent by the current bot. Do not treat this repository as production-ready until those items and live integration tests are completed.

Only contact recipients with documented consent. Respect provider terms and sending quotas. Never provide an email account's primary password; use OAuth2 or provider-issued app passwords/dedicated SMTP credentials. The SMTP password message is deleted from the Telegram chat on a best-effort basis, and credentials are encrypted before database storage.

## Local / VPS deployment

1. Copy .env.example to .env.
2. Set BOT_TOKEN, OWNER_TELEGRAM_ID, ENCRYPTION_KEY, and a strong random POSTGRES_PASSWORD. Keep the .env file private.
3. Ensure the password in POSTGRES_PASSWORD matches the placeholder in DATABASE_URL if you run outside Docker Compose. Compose overrides the application database URL from POSTGRES_PASSWORD.
4. Generate the encryption key:

~~~bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
~~~

5. Run:

~~~bash
chmod +x scripts/*.sh
./scripts/install.sh
~~~

The backup service creates SQL and JSON snapshots every six hours by default, keeps the newest eight of each, and attempts to send them to the configured owner in Telegram. Telegram's document size limit may prevent very large backups from being delivered; they remain in the persistent Docker backup volume.

To restore a SQL backup downloaded from Telegram, place it on the VPS and run:

~~~bash
./scripts/restore.sh /path/to/backup.sql
~~~

The restore script asks for explicit confirmation because the SQL archive contains drop statements.

## Railway

Railway deployment is not yet a one-click ready setup. It requires separate bot, worker, beat, migration, PostgreSQL and Redis services, persistent storage for backups, and service-specific start commands and variables. Do not deploy the current Compose file as if Railway automatically provisions every dependency.

## Development

~~~bash
pip install -e '.[dev]'
python -m compileall -q app tests migrations
pytest -q
~~~
