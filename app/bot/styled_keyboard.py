"""Telegram inline-button style settings (group defaults + per-button overrides)."""
from aiogram.utils.keyboard import InlineKeyboardBuilder as _InlineKeyboardBuilder
from sqlalchemy import select

from app.database.models import BotText
from app.database.session import SessionLocal

VALID_STYLES = {"primary", "success", "danger"}
GROUPS = {
    "general": "عمومی",
    "menu": "منوی اصلی",
    "settings": "تنظیمات",
    "accounts": "حساب‌های ایمیل",
    "recipients": "گیرندگان",
    "campaigns": "کمپین‌ها",
    "templates": "قالب‌ها",
    "reports": "گزارش‌ها",
    "security": "امنیت و مدیران",
}
GROUP_STYLES = {}
BUTTON_STYLES = {}

BUTTON_CHOICES = {
    "menu:dashboard": "📊 داشبورد",
    "menu:accounts": "📮 حساب‌های ایمیل",
    "menu:recipients": "👥 گیرندگان",
    "menu:campaigns": "📨 کمپین‌ها",
    "menu:templates": "🗂 قالب‌ها",
    "menu:reports": "📈 گزارش‌ها",
    "menu:settings": "⚙️ تنظیمات ربات",
    "menu:help": "❓ راهنما",
    "menu:home": "🔙 بازگشت به منوی اصلی",
    "settings:limits": "⏱ محدودیت‌های ارسال",
    "settings:timezone": "🌍 منطقه زمانی",
    "settings:button_styles": "🎨 مدیریت رنگ دکمه‌ها",
    "textedit:list": "📝 مدیریت متن‌ها",
    "textedit:category:buttons": "🔘 دسته مدیریت دکمه‌ها",
    "textedit:category:texts": "📝 دسته مدیریت متن‌ها",
    "campaign:toggle:*": "☑️ انتخاب فرستنده کمپین",
    "campaign:rtoggle:*": "☑️ انتخاب گیرنده کمپین",
    "campaign:accounts_done": "ادامه انتخاب فرستنده‌ها",
    "campaign:radd": "➕ افزودن گیرنده به کمپین",
    "campaign:rdone": "ادامه انتخاب گیرنده‌ها",
    "campaign:back_senders": "بازگشت به فرستنده‌ها",
    "campaign:back_recipients": "بازگشت به گیرنده‌ها",
    "campaign:back_subject": "بازگشت به موضوع",
    "campaign:back_body": "بازگشت به متن",
    "campaign:back_duration": "بازگشت به مدت",
    "campaign:review:*": "🔍 پیش‌نمایش کمپین",
    "campaign:list": "📋 فهرست کمپین‌ها",
    "campaign:stats:*": "📊 گزارش کمپین",
    "campaign:approve:*": "✅ تأیید نهایی کمپین",
    "campaign:rconsent_yes": "✅ تأیید رضایت گیرنده",
    "campaign:rconsent_no": "❌ رد رضایت گیرنده",
    "campaign:cancel:*": "✖️ لغو کمپین",
    "campaign:pause:*": "⏸ توقف کمپین",
    "campaign:resume:*": "▶️ ادامه کمپین",
    "account:add_smtp": "➕ افزودن Gmail",
    "account:list": "📋 فهرست حساب‌ها",
    "account:test:*": "🔌 تست حساب ایمیل",
    "account:disable:*": "⏸ غیرفعال‌سازی حساب",
    "security:disable:*": "غیرفعال‌سازی مدیر",
    "security:role:campaigns": "مدیر کمپین‌ها",
    "security:role:recipients": "مدیر گیرندگان",
    "security:role:reports": "فقط گزارش‌ها",
    "security:add_admin": "➕ افزودن مدیر",
    "security:cancel": "🔙 لغو افزودن مدیر",
}
BUTTON_KEYS = {label: key for key, label in BUTTON_CHOICES.items()}

def group_for_callback(callback_data: str | None) -> str:
    if not callback_data:
        return "general"
    prefix = callback_data.split(":", 1)[0]
    if prefix == "menu":
        return "menu"
    if prefix in {"settings", "textedit"}:
        return "settings"
    if prefix == "account":
        return "accounts"
    if prefix == "recipient":
        return "recipients"
    if prefix == "campaign":
        return "campaigns"
    if prefix == "template":
        return "templates"
    if prefix == "report":
        return "reports"
    if prefix == "security":
        return "security"
    return "general"

def _button_override(callback_data: str) -> str | None:
    if callback_data in BUTTON_STYLES:
        return BUTTON_STYLES[callback_data]
    for pattern, style in BUTTON_STYLES.items():
        if pattern.endswith("*") and callback_data.startswith(pattern[:-1]):
            return style
    return None

def style_for_callback(callback_data: str | None) -> str:
    override = _button_override(callback_data) if callback_data else None
    if override:
        return override
    return GROUP_STYLES.get(group_for_callback(callback_data), "primary")

async def load_button_styles() -> None:
    GROUP_STYLES.clear()
    BUTTON_STYLES.clear()
    async with SessionLocal() as session:
        rows = (await session.scalars(
            select(BotText).where(BotText.key.like("button_style:%"))
        )).all()
    for row in rows:
        parts = row.key.split(":", 2)
        if len(parts) != 3 or row.value not in VALID_STYLES:
            continue
        if parts[1] == "group" and parts[2] in GROUPS:
            GROUP_STYLES[parts[2]] = row.value
        elif parts[1] == "button" and parts[2] in BUTTON_CHOICES:
            BUTTON_STYLES[parts[2]] = row.value

async def save_button_style(kind: str, key: str, style: str | None) -> None:
    if kind not in {"group", "button"} or style not in VALID_STYLES | {None}:
        raise ValueError("Invalid button style")
    if kind == "group" and key not in GROUPS:
        raise ValueError("Invalid button group")
    if kind == "button" and key not in BUTTON_CHOICES:
        raise ValueError("Invalid button")
    db_key = f"button_style:{kind}:{key}"
    async with SessionLocal() as session:
        row = await session.scalar(select(BotText).where(BotText.key == db_key))
        if style is None:
            if row:
                await session.delete(row)
        elif row:
            row.value = style
        else:
            session.add(BotText(key=db_key, value=style))
        await session.commit()
    target = GROUP_STYLES if kind == "group" else BUTTON_STYLES
    if style is None:
        target.pop(key, None)
    else:
        target[key] = style

class InlineKeyboardBuilder(_InlineKeyboardBuilder):
    """Builder that applies live DB-backed defaults and per-button overrides."""
    def button(self, *args, **kwargs):
        callback_data = kwargs.get("callback_data")
        if kwargs.get("style") is None:
            kwargs["style"] = style_for_callback(callback_data)
        return super().button(*args, **kwargs)
