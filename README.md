# Mail Commander

Telegram-first email campaign manager built with Python 3.11+, aiogram 3, PostgreSQL, Redis and Celery. There is no web admin panel; management is through the Telegram bot. A small public HTTPS endpoint is included only for one-click email unsubscribe.

## Implemented

- Persian Telegram management menu, dashboard counts and global wizard cancellation.
- PostgreSQL models and Alembic initial migration.
- SMTP account wizard with connection/authentication check, re-test and disable actions; SMTP credentials are Fernet-encrypted at rest. The password message is deleted from Telegram on a best-effort basis.
- Manual recipient registration requiring a consent source.
- CSV import requires explicit consent=true and a consent source; unsubscribed records are not reactivated by CSV import. CSV export is available.
- Email template creation and listing.
- Campaign draft wizard with plain-text and optional HTML body, preview, eligible-recipient count, explicit authorized-manager approval, immediate send or one-time scheduled send; campaign progress, pause, resume and cancel controls.
- Celery worker with queued deliveries, duplicate-prevention keys, per-account hourly/daily app limits, retry handling, and conservative handling of interrupted in-flight messages to avoid automatic duplicate sends.
- Public unsubscribe page and RFC 8058 one-click unsubscribe headers. Campaign approval is blocked until PUBLIC_BASE_URL is configured with HTTPS.
- Role-based admins (campaign manager, recipient manager, report viewer) and audit events for key recipient, account, campaign and admin actions.
- Delivery and campaign summary/error reports.
- Docker Compose services for PostgreSQL, Redis, bot, web unsubscribe endpoint, worker, scheduler, migrations and periodic SQL+JSON backups.
- Backup retention and owner Telegram notification/delivery.
- First-install script prompts for only the Telegram bot token and owner Telegram ID; database password and encryption key are generated automatically.
- Update, manual backup and SQL restore scripts.
- Railway process definitions and GitHub Actions compile/test workflow.

## Still incomplete / not yet production-verified

- Gmail and Outlook OAuth2 flows; current account connection is SMTP only.
- Campaign pause/resume/cancel controls, recurring schedules, recipient groups, HTML editing and template selection inside the campaign wizard.
- Advanced analytics, bounce/complaint webhooks, role-based multi-admin management, full settings UI, and JSON restore.
- Railway services have not been provisioned or deployed. A Procfile is provided, but Railway still needs separate services and variables.
- No live SMTP delivery, provider quota, Telegram notification or full Docker deployment test has been performed in this environment. CI verifies Python package installation, compilation and unit tests only.

Do not consider the system production-ready until the remaining items and live integration tests are completed. Only send to recipients with documented consent. Respect provider terms and quotas. Never use an email account's primary password; use OAuth2 or provider-issued app passwords/dedicated SMTP credentials.

## Linux VPS quick start

1. Clone this repository and enter its directory.
2. Run:

~~~bash
chmod +x scripts/*.sh
./scripts/install.sh
~~~

3. Enter the Telegram bot token and owner Telegram numeric ID when prompted.
4. Configure a public domain with HTTPS pointing to the web service, then set PUBLIC_BASE_URL in .env to that HTTPS origin before approving campaigns.

The backup service creates SQL and JSON snapshots every six hours by default, keeps the newest eight of each, and attempts to send both files to the configured owner in Telegram. Large files may exceed Telegram's document limit but remain in the persistent backup volume.

To restore a SQL backup downloaded from Telegram, copy it to the VPS and run:

~~~bash
./scripts/restore.sh /path/to/backup.sql
~~~

The restore script requires typing RESTORE because the archive contains DROP statements.

## Railway deployment outline

Create separate services from this repository:

- bot: Procfile process bot
- worker: Procfile process worker
- beat: Procfile process beat
- web: Procfile process web; expose the generated domain and set PUBLIC_BASE_URL to its HTTPS URL
- backup: Procfile process backup with a persistent volume mounted at /backups
- migration: run Procfile process migrate as a pre-deploy / one-off command

Attach Railway PostgreSQL and Redis plugins and set DATABASE_URL and REDIS_URL for every service. Set BOT_TOKEN, OWNER_TELEGRAM_ID, ENCRYPTION_KEY, APP_TIMEZONE, DEFAULT_MAX_PER_HOUR, DEFAULT_MAX_PER_DAY and MAX_RECIPIENTS_PER_CAMPAIGN. Do not start the bot until the migration process has completed. The Railway setup is documented but not yet automatically provisioned.

## Development

~~~bash
pip install -e '.[dev]'
python -m compileall -q app tests migrations
pytest -q
~~~
