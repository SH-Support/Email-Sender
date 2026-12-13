import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.redis import RedisStorage
from redis.asyncio import Redis

from app.bot.handlers.start import router as start_router
from app.bot.handlers.menu import router as menu_router
from app.bot.handlers.recipients import router as recipients_router
from app.bot.handlers.accounts import router as accounts_router
from app.bot.handlers.campaigns import router as campaigns_router
from app.bot.handlers.templates import router as templates_router
from app.bot.handlers.security import router as security_router
from app.bot.handlers.reports import router as reports_router\nfrom app.bot.handlers.telegram_reporter import router as telegram_reporter_router
from app.bot.handlers.texts import router as texts_router
from app.bot.handlers.settings import router as settings_router
from app.core.config import settings
from app.bot.middlewares import CancelMiddleware
from app.bot.styled_keyboard import load_button_styles


async def main() -> None:
    logging.basicConfig(level=settings.log_level)
    bot = Bot(token=settings.bot_token.get_secret_value())
    redis = Redis.from_url(settings.redis_url)
    await load_button_styles()
    dispatcher = Dispatcher(storage=RedisStorage(redis=redis))
    dispatcher.message.middleware(CancelMiddleware())
    dispatcher.include_router(texts_router)
    dispatcher.include_router(settings_router)
    dispatcher.include_router(security_router)
    dispatcher.include_router(telegram_reporter_router)\n    dispatcher.include_router(reports_router)
    dispatcher.include_router(templates_router)
    dispatcher.include_router(campaigns_router)
    dispatcher.include_router(accounts_router)
    dispatcher.include_router(recipients_router)
    dispatcher.include_router(menu_router)
    dispatcher.include_router(start_router)
    try:
        await dispatcher.start_polling(bot)
    finally:
        await bot.session.close()
        await redis.aclose()


if __name__ == "__main__":
    asyncio.run(main())
