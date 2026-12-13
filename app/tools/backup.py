import argparse
import asyncio
import json
import os
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
import subprocess
from uuid import UUID

import asyncpg
from sqlalchemy.engine import make_url
from aiogram import Bot
from aiogram.types import FSInputFile

from app.core.config import settings

BACKUP_DIR = Path(os.getenv("BACKUP_DIR", "/backups"))
KEEP = int(os.getenv("BACKUP_KEEP", "8"))
INTERVAL = int(os.getenv("BACKUP_INTERVAL_SECONDS", "21600"))


def json_default(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (Decimal, UUID)):
        return str(value)
    if isinstance(value, bytes):
        return value.hex()
    raise TypeError(f"Unsupported JSON value: {type(value).__name__}")


async def create_backup() -> tuple[Path, Path]:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    sql_path = BACKUP_DIR / f"mail-commander-{stamp}.sql"
    json_path = BACKUP_DIR / f"mail-commander-{stamp}.json"
    url = make_url(settings.database_url)
    env = os.environ.copy()
    env["PGPASSWORD"] = url.password or ""
    command = [
        "pg_dump", "--host", url.host or "postgres",
        "--port", str(url.port or 5432), "--username", url.username or "mailcommander",
        "--dbname", url.database or "mailcommander", "--no-owner", "--no-privileges",
        "--clean", "--if-exists", "--file", str(sql_path),
    ]
    subprocess.run(command, env=env, check=True, capture_output=True, text=True)
    conn = await asyncpg.connect(
        host=url.host or "postgres", port=url.port or 5432,
        user=url.username or "mailcommander", password=url.password,
        database=url.database or "mailcommander",
    )
    try:
        table_rows = await conn.fetch(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename"
        )
        snapshot = {"created_at": datetime.now(timezone.utc).isoformat(), "tables": {}}
        for item in table_rows:
            table = item["tablename"]
            rows = await conn.fetch(f'SELECT * FROM "{table}"')
            snapshot["tables"][table] = [dict(row) for row in rows]
        json_path.write_text(json.dumps(snapshot, ensure_ascii=False, default=json_default), encoding="utf-8")
    finally:
        await conn.close()
    for suffix in ("sql", "json"):
        old = sorted(BACKUP_DIR.glob(f"mail-commander-*.{suffix}"), key=lambda p: p.stat().st_mtime, reverse=True)
        for path in old[KEEP:]:
            path.unlink(missing_ok=True)
    return sql_path, json_path


async def notify_owner(sql_path: Path, json_path: Path) -> None:
    bot = Bot(token=settings.bot_token.get_secret_value())
    try:
        await bot.send_message(settings.owner_telegram_id, f"✅ پشتیبان‌گیری انجام شد.\nSQL: {sql_path.name}\nJSON: {json_path.name}")
        for path in (sql_path, json_path):
            if path.stat().st_size <= 45 * 1024 * 1024:
                await bot.send_document(settings.owner_telegram_id, FSInputFile(path))
            else:
                await bot.send_message(settings.owner_telegram_id, f"فایل {path.name} از سقف ارسال تلگرام بزرگ‌تر است؛ روی فضای پشتیبان ذخیره شد.")
    finally:
        await bot.session.close()


async def main(loop: bool) -> None:
    while True:
        try:
            sql_path, json_path = await create_backup()
            await notify_owner(sql_path, json_path)
        except Exception as exc:
            bot = Bot(token=settings.bot_token.get_secret_value())
            try:
                await bot.send_message(settings.owner_telegram_id, f"⚠️ پشتیبان‌گیری ناموفق بود: {type(exc).__name__}")
            finally:
                await bot.session.close()
            if not loop:
                raise
        if not loop:
            return
        await asyncio.sleep(INTERVAL)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--loop", action="store_true")
    args = parser.parse_args()
    asyncio.run(main(args.loop))
