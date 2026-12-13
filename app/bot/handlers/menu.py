from aiogram import Router, F
from aiogram.types import CallbackQuery
from sqlalchemy import func, select

from app.bot.keyboards import main_menu, section_menu
from app.core.config import settings
from app.database.models import Campaign, EmailAccount, Recipient
from app.database.session import SessionLocal

router = Router()
TITLES = {
    "accounts": "📮 مدیریت حساب‌های ایمیل",
    "recipients": "👥 مدیریت گیرندگان",
    "campaigns": "📨 مدیریت کمپین‌ها",
    "templates": "🗂 مدیریت قالب‌ها",
    "reports": "📈 گزارش‌ها",
    "settings": "⚙️ تنظیمات",
    "security": "🛡 امنیت و مدیران",
    "dashboard": "📊 داشبورد",
    "help": "❓ راهنما",
}


def is_owner(query: CallbackQuery) -> bool:
    return bool(query.from_user and query.from_user.id == settings.owner_telegram_id)


@router.callback_query(F.data == "menu:home")
async def home(query: CallbackQuery) -> None:
    if not is_owner(query):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    await query.message.edit_text("✉️ <b>Mail Commander</b>\nمدیریت سامانه ارسال ایمیل", reply_markup=main_menu(), parse_mode="HTML")
    await query.answer()


@router.callback_query(F.data.startswith("menu:"))
async def open_section(query: CallbackQuery) -> None:
    if not is_owner(query):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    section = query.data.split(":", 1)[1]
    if section == "home":
        return
    if section == "dashboard":
        async with SessionLocal() as session:
            accounts = await session.scalar(select(func.count()).select_from(EmailAccount))
            recipients = await session.scalar(select(func.count()).select_from(Recipient))
            campaigns = await session.scalar(select(func.count()).select_from(Campaign))
        body = (
            "📊 <b>داشبورد</b>\n\n"
            f"📮 حساب‌ها: <b>{accounts or 0}</b>\n"
            f"👥 گیرندگان: <b>{recipients or 0}</b>\n"
            f"📨 کمپین‌ها: <b>{campaigns or 0}</b>\n\n"
            "ارسال فقط برای گیرندگان دارای رضایت معتبر و پس از تأیید صریح کمپین مجاز است."
        )
    else:
        body = TITLES.get(section, "بخش موردنظر") + "\n\nاز گزینه‌های زیر استفاده کنید."
    await query.message.edit_text(body, reply_markup=section_menu(section), parse_mode="HTML")
    await query.answer()
