from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import Message
from app.core.config import settings

router = Router()

@router.message(CommandStart())
async def start_handler(message: Message) -> None:
    if message.from_user is None or message.from_user.id != settings.owner_telegram_id:
        await message.answer("⛔ دسترسی مجاز نیست.")
        return
    await message.answer(
        "✉️ <b>Mail Commander</b>\n\n"
        "زیرساخت اولیه فعال است. ارسال ایمیل تا زمان تکمیل اتصال امن حساب، ثبت رضایت گیرندگان "
        "و تأیید نهایی کمپین غیرفعال است.",
        parse_mode="HTML",
    )
