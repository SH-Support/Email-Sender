from aiogram import Router, F
from aiogram.types import CallbackQuery

from app.core.config import settings

router = Router()


def owner_only(user_id: int) -> bool:
    return user_id == settings.owner_telegram_id


@router.callback_query(F.data == "settings:limits")
async def show_limits(query: CallbackQuery) -> None:
    if not owner_only(query.from_user.id):
        await query.answer("فقط مالک ربات دسترسی دارد.", show_alert=True)
        return
    text = (
        "⏱ <b>محدودیت‌های ارسال فعلی</b>\n\n"
        f"حداکثر در ساعت برای هر حساب: <b>{settings.default_max_per_hour}</b>\n"
        f"حداکثر در روز برای هر حساب: <b>{settings.default_max_per_day}</b>\n"
        f"حداکثر گیرنده در هر کمپین: <b>{settings.max_recipients_per_campaign}</b>\n\n"
        "این مقادیر از متغیرهای محیطی سرویس خوانده می‌شوند و برای تغییرشان باید تنظیمات محیطی Railway یا سرور را به‌روزرسانی و سرویس را راه‌اندازی مجدد کنید."
    )
    await query.message.edit_text(text, reply_markup=__import__("app.bot.keyboards", fromlist=["settings_menu"]).settings_menu() if False else None, parse_mode="HTML")
    await query.answer()


@router.callback_query(F.data == "settings:timezone")
async def show_timezone(query: CallbackQuery) -> None:
    if not owner_only(query.from_user.id):
        await query.answer("فقط مالک ربات دسترسی دارد.", show_alert=True)
        return
    from app.bot.keyboards import settings_menu
    text = (
        "🌍 <b>منطقه زمانی ربات</b>\n\n"
        f"منطقه زمانی فعلی: <code>{settings.app_timezone}</code>\n\n"
        "برای تغییر، مقدار APP_TIMEZONE را در متغیرهای محیطی Railway یا سرور تنظیم و سرویس را راه‌اندازی مجدد کنید."
    )
    await query.message.edit_text(text, reply_markup=await settings_menu(), parse_mode="HTML")
    await query.answer()
