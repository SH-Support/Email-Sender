from aiogram.types import InlineKeyboardMarkup
from app.bot.styled_keyboard import InlineKeyboardBuilder
from app.bot.handlers.texts import get_button_text


async def main_menu() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    items = [
        ("menu:dashboard", "📊 داشبورد"), ("menu:accounts", "📮 حساب‌های ایمیل"),
        ("menu:recipients", "👥 گیرندگان"), ("menu:campaigns", "📨 کمپین‌ها"),
        ("menu:templates", "🗂 قالب‌ها"), ("menu:reports", "📈 گزارش‌ها"), ("menu:telegram_reporter", "🚩 Telegram Reporter"),
        ("menu:settings", "⚙️ تنظیمات ربات"), ("menu:help", "❓ راهنما"),
    ]
    for callback, default in items:
        kb.button(text=await get_button_text(callback, default), callback_data=callback)
    kb.adjust(2, 2, 2, 2, 1, 1)
    return kb.as_markup()


async def settings_menu() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    items = [
        ("settings:limits", "⏱ محدودیت‌های ارسال"),
        ("settings:timezone", "🌍 منطقه زمانی"),
        ("security:admins", "👤 مدیریت مدیران"),
        ("settings:button_styles", "🎨 مدیریت رنگ دکمه‌ها"),
        ("textedit:list", "📝 مدیریت متن‌ها"),
    ]
    for callback, default in items:
        kb.button(text=await get_button_text(callback, default), callback_data=callback)
    kb.button(text=await get_button_text("menu:home", "🔙 بازگشت به منوی اصلی"), callback_data="menu:home")
    kb.adjust(1)
    return kb.as_markup()


def section_menu(section: str) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    actions = {
        "accounts": [("➕ افزودن Gmail (Apps Script)", "account:add_smtp"), ("📋 فهرست حساب‌ها", "account:list")],
        "recipients": [
            ("➕ افزودن گیرنده", "recipient:add"),
            ("📋 فهرست گیرندگان", "recipient:list"),
            ("📥 ورود CSV", "recipient:import"),
            ("📤 خروجی CSV", "recipient:export"),
        ],
        "campaigns": [("➕ ساخت کمپین", "campaign:create"), ("📋 کمپین‌ها", "campaign:list")],
        "templates": [("📚 قالب‌های آماده", "template:ready"), ("➕ ساخت قالب شخصی", "template:add"), ("🗃 قالب‌های من", "template:mine"), ("🌐 قالب‌های عمومی", "template:public")],
        "reports": [("📊 آمار ارسال", "report:summary"), ("🧾 گزارش خطاها", "report:errors")],\n        "telegram_reporter": [("➕ ثبت پرونده تخلف", "telegram_report:create"), ("📋 پرونده‌های ثبت‌شده", "telegram_report:list")],
        "settings": [("⏱ محدودیت ارسال", "settings:limits"), ("🌍 منطقه زمانی", "settings:timezone")],
        "security": [("👤 مدیران", "security:admins"), ("📜 گزارش فعالیت", "security:audit")],
        "dashboard": [("🔄 بروزرسانی", "menu:dashboard")],
        "help": [("📖 راهنمای استفاده", "help:guide")],
    }
    for label, data in actions.get(section, []):
        kb.button(text=label, callback_data=data)
    kb.button(text="🔙 بازگشت", callback_data="menu:home")
    kb.adjust(2, 2, 1) if section == "templates" else kb.adjust(1)
    return kb.as_markup()
