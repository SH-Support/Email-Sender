from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def main_menu() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(text="📊 داشبورد", callback_data="menu:dashboard")
    kb.button(text="📮 حساب‌های ایمیل", callback_data="menu:accounts")
    kb.button(text="👥 گیرندگان", callback_data="menu:recipients")
    kb.button(text="📨 کمپین‌ها", callback_data="menu:campaigns")
    kb.button(text="🗂 قالب‌ها", callback_data="menu:templates")
    kb.button(text="📈 گزارش‌ها", callback_data="menu:reports")
    kb.button(text="⚙️ تنظیمات ارسال", callback_data="menu:settings")
    kb.button(text="🛡 امنیت و مدیران", callback_data="menu:security")
    kb.button(text="❓ راهنما", callback_data="menu:help")
    kb.button(text="📝 مدیریت متن‌ها", callback_data="textedit:list")
    kb.adjust(2, 2, 2, 2, 1, 1)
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
        "templates": [("➕ قالب جدید", "template:add"), ("📋 قالب‌ها", "template:list")],
        "reports": [("📊 آمار ارسال", "report:summary"), ("🧾 گزارش خطاها", "report:errors")],
        "settings": [("⏱ محدودیت ارسال", "settings:limits"), ("🌍 منطقه زمانی", "settings:timezone")],
        "security": [("👤 مدیران", "security:admins"), ("📜 گزارش فعالیت", "security:audit")],
        "dashboard": [("🔄 بروزرسانی", "menu:dashboard")],
        "help": [("📖 راهنمای استفاده", "help:guide")],
    }
    for label, data in actions.get(section, []):
        kb.button(text=label, callback_data=data)
    kb.button(text="🔙 بازگشت", callback_data="menu:home")
    kb.adjust(1)
    return kb.as_markup()
