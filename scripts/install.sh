#!/usr/bin/env bash
set -euo pipefail
if [[ ! -f .env ]]; then
  cp .env.example .env
  echo "Created .env. Set BOT_TOKEN, OWNER_TELEGRAM_ID, ENCRYPTION_KEY and POSTGRES_PASSWORD, then run this script again."
  exit 1
fi
docker compose up -d --build
docker compose ps
