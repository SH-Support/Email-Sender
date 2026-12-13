#!/usr/bin/env bash
set -euo pipefail

if [[ ! -f .env ]]; then
  read -r -s -p "Telegram bot token: " BOT_TOKEN
  echo
  read -r -p "Owner Telegram numeric ID: " OWNER_TELEGRAM_ID
  if [[ -z "$BOT_TOKEN" || ! "$OWNER_TELEGRAM_ID" =~ ^[0-9]+$ ]]; then
    echo "A bot token and numeric Telegram owner ID are required." >&2
    exit 2
  fi
  command -v python3 >/dev/null
  command -v openssl >/dev/null
  POSTGRES_PASSWORD="$(openssl rand -hex 24)"
  ENCRYPTION_KEY="$(python3 -c 'import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())')"
  umask 077
  cat > .env <<EOF
BOT_TOKEN=$BOT_TOKEN
OWNER_TELEGRAM_ID=$OWNER_TELEGRAM_ID
DATABASE_URL=postgresql+asyncpg://mailcommander:$POSTGRES_PASSWORD@postgres:5432/mailcommander
REDIS_URL=redis://redis:6379/0
ENCRYPTION_KEY=$ENCRYPTION_KEY
PUBLIC_BASE_URL=
WEB_PORT=8080
APP_ENV=production
APP_TIMEZONE=UTC
LOG_LEVEL=INFO
DEFAULT_MAX_PER_HOUR=50
DEFAULT_MAX_PER_DAY=300
MAX_RECIPIENTS_PER_CAMPAIGN=500
POSTGRES_PASSWORD=$POSTGRES_PASSWORD
BACKUP_KEEP=8
BACKUP_INTERVAL_SECONDS=21600
EOF
  unset BOT_TOKEN POSTGRES_PASSWORD ENCRYPTION_KEY
  echo "Secure .env created. Database password and encryption key were generated automatically."
  echo "Set PUBLIC_BASE_URL to your public HTTPS domain before approving any campaign."
fi

docker compose up -d --build
docker compose ps
