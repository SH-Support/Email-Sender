from aiogram import Router, F
from aiogram.types import CallbackQuery
from aiogram.fsm.context import FSMContext
from sqlalchemy import func, select

from app.bot.keyboards import main_menu, section_menu, settings_menu
from app.core.config import settings
from app.database.models import Campaign, EmailAccount, Recipient
from app.database.session import SessionLocal
from app.services.permissions import has_permission, is_admin
from app.bot.handlers.texts import get_bot_text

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


@router.callback_query(F.data == "menu:home")
async def home(query: CallbackQuery, state: FSMContext) -> None:
    if not await is_admin(query.from_user.id):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    await state.clear()
    await query.message.edit_text(await get_bot_text("home"), reply_markup=await main_menu(), parse_mode="HTML")
    await query.answer()


@router.callback_query(F.data.startswith("menu:"))
async def open_section(query: CallbackQuery, state: FSMContext) -> None:
    section = query.data.split(":", 1)[1]
    if section == "home":
        return
    await state.clear()
    if section in {"accounts", "settings"}:
        allowed = query.from_user.id == settings.owner_telegram_id
    elif section in {"campaigns", "templates"}:
        allowed = await has_permission(query.from_user.id, "campaigns")
    elif section == "recipients":
        allowed = await has_permission(query.from_user.id, "recipients")
    elif section == "reports":
        allowed = await has_permission(query.from_user.id, "reports")
    elif section == "telegram_reporter":
        allowed = query.from_user.id == settings.owner_telegram_id
    else:
        allowed = await is_admin(query.from_user.id)
    if not allowed:
        await query.answer("برای این بخش مجوز ندارید.", show_alert=True)
        return
    if section == "settings":
        await query.message.edit_text(await get_bot_text("settings"), reply_markup=await settings_menu(), parse_mode="HTML")
        await query.answer()
        return
    if section == "dashboard":
        async with SessionLocal() as session:
            accounts = await session.scalar(select(func.count()).select_from(EmailAccount))
            recipients = await session.scalar(select(func.count()).select_from(Recipient))
            campaigns = await session.scalar(select(func.count()).select_from(Campaign))
        dashboard_intro = await get_bot_text("dashboard")
        body = (
            dashboard_intro + "\n\n"
            f"📮 حساب‌ها: <b>{accounts or 0}</b>\n"
            f"👥 گیرندگان: <b>{recipients or 0}</b>\n"
            f"📨 کمپین‌ها: <b>{campaigns or 0}</b>\n\n"
            "ارسال فقط برای گیرندگان دارای رضایت معتبر و پس از تأیید صریح کمپین مجاز است."
        )
    else:
        body = await get_bot_text(section) or (TITLES.get(section, "بخش موردنظر") + "\n\nاز گزینه‌های زیر استفاده کنید.")
    await query.message.edit_text(body, reply_markup=section_menu(section), parse_mode="HTML")
    await query.answer()
