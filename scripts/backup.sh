#!/usr/bin/env bash
set -euo pipefail
docker compose run --rm backup python -m app.tools.backup
