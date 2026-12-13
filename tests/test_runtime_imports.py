import importlib
import os


os.environ.setdefault("BOT_TOKEN", "123456:unit-test-token")
os.environ.setdefault("OWNER_TELEGRAM_ID", "123456")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://user:password@localhost/mailcommander")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("ENCRYPTION_KEY", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=")
os.environ.setdefault("PUBLIC_BASE_URL", "https://mail.example.test")


def test_application_modules_import_without_external_services() -> None:
    modules = [
        "app.__main__",
        "app.bot.middlewares",
        "app.api",
        "app.bot.handlers.accounts",
        "app.bot.handlers.campaigns",
        "app.bot.handlers.menu",
        "app.bot.handlers.recipients",
        "app.bot.handlers.reports",
        "app.bot.handlers.security",
        "app.bot.handlers.templates",
        "app.tools.backup",
        "app.workers.tasks",
    ]
    for module in modules:
        importlib.import_module(module)
