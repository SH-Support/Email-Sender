from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message
from app.bot.keyboards import main_menu
from app.services.permissions import is_admin
from app.bot.handlers.texts import get_bot_text

router = Router()


@router.message(CommandStart())
async def start_handler(message: Message) -> None:
    if message.from_user is None or not await is_admin(message.from_user.id):
        await message.answer("⛔ دسترسی مجاز نیست.")
        return
    await message.answer(
        "✉️ <b>Mail Commander</b>\n\n"
        "به مرکز مدیریت خوش آمدید. از منوی زیر بخش موردنظر را انتخاب کنید.\n"
        "ارسال کمپین فقط برای گیرندگان دارای رضایت و پس از تأیید صریح مالک/مدیر مجاز انجام می‌شود.",
        reply_markup=main_menu(),
        parse_mode="HTML",
    )
