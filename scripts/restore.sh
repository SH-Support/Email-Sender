#!/usr/bin/env bash
set -euo pipefail
if [[ $# -ne 1 ]]; then
  echo "Usage: ./scripts/restore.sh backups/<backup-file>.sql" >&2
  exit 2
fi
FILE="$1"
if [[ ! -f "$FILE" ]]; then
  echo "Backup file not found: $FILE" >&2
  exit 2
fi
echo "WARNING: this SQL backup includes DROP statements and will replace matching database objects."
read -r -p "Type RESTORE to continue: " CONFIRM
if [[ "$CONFIRM" != "RESTORE" ]]; then
  echo "Restore cancelled."
  exit 1
fi
docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U mailcommander -d mailcommander < "$FILE"
echo "Restore completed. Restarting application services..."
docker compose restart bot worker beat
