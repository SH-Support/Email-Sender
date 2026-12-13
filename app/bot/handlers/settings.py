from aiogram import Router, F
from aiogram.types import CallbackQuery

from app.core.config import settings
from app.bot.keyboards import settings_menu
from app.bot.keyboards import settings_menu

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
    await query.message.edit_text(text, reply_markup=await settings_menu(), parse_mode="HTML")
    await query.answer()


@router.callback_query(F.data == "settings:timezone")
async def show_timezone(query: CallbackQuery) -> None:
    if not owner_only(query.from_user.id):
        await query.answer("فقط مالک ربات دسترسی دارد.", show_alert=True)
        return
    text = (
        "🌍 <b>منطقه زمانی ربات</b>\n\n"
        f"منطقه زمانی فعلی: <code>{settings.app_timezone}</code>\n\n"
        "برای تغییر، مقدار APP_TIMEZONE را در متغیرهای محیطی Railway یا سرور تنظیم و سرویس را راه‌اندازی مجدد کنید."
    )
    await query.message.edit_text(text, reply_markup=await settings_menu(), parse_mode="HTML")
    await query.answer()


STYLE_LABELS = {"primary": "🔵 آبی", "success": "🟢 سبز", "danger": "🔴 قرمز"}

def _style_keyboard(kind: str, key: str):
    kb = InlineKeyboardBuilder()
    for style, label in STYLE_LABELS.items():
        target = "g" if kind == "group" else "b"
        kb.button(text=label, callback_data=f"btnstyle:set{target}:{key}:{style}")
    if kind == "button":
        kb.button(text="↩️ استفاده از رنگ گروه", callback_data=f"btnstyle:inherit:{key}")
    kb.button(text="🔙 بازگشت", callback_data="settings:button_styles")
    kb.adjust(1)
    return kb.as_markup()

@router.callback_query(F.data == "settings:button_styles")
async def button_styles_home(query: CallbackQuery) -> None:
    if not owner_only(query.from_user.id):
        await query.answer("فقط مالک ربات دسترسی دارد.", show_alert=True)
        return
    await load_button_styles()
    kb = InlineKeyboardBuilder()
    kb.button(text="🎨 رنگ‌بندی گروه‌ها", callback_data="btnstyle:groups")
    kb.button(text="🔘 رنگ اختصاصی هر دکمه", callback_data="btnstyle:buttons")
    kb.button(text="♻️ بازگردانی همه رنگ‌ها", callback_data="btnstyle:reset")
    kb.button(text="🔙 بازگشت به تنظیمات", callback_data="menu:settings")
    kb.adjust(1)
    await query.message.edit_text(
        "🎨 <b>مدیریت رنگ دکمه‌های شیشه‌ای</b>\\n\\n"
        "می‌توانی برای هر گروه یک رنگ پیش‌فرض تعیین کنی و برای دکمه‌های خاص، رنگ مستقل بگذاری. "
        "رنگ اختصاصی هر دکمه بر رنگ گروه اولویت دارد.",
        reply_markup=kb.as_markup(), parse_mode="HTML")
    await query.answer()

@router.callback_query(F.data == "btnstyle:groups")
async def button_style_groups(query: CallbackQuery) -> None:
    if not owner_only(query.from_user.id):
        await query.answer("فقط مالک ربات دسترسی دارد.", show_alert=True); return
    await load_button_styles()
    kb = InlineKeyboardBuilder()
    for key, label in GROUPS.items():
        current = STYLE_LABELS.get(__import__("app.bot.styled_keyboard", fromlist=["GROUP_STYLES"]).GROUP_STYLES.get(key, "primary"), "🔵 آبی")
        kb.button(text=f"{label} · {current}", callback_data=f"btnstyle:pickg:{key}")
    kb.button(text="🔙 بازگشت", callback_data="settings:button_styles"); kb.adjust(1)
    await query.message.edit_text("🎨 <b>انتخاب گروه</b>\\nگروه موردنظر را انتخاب کن:", reply_markup=kb.as_markup(), parse_mode="HTML")
    await query.answer()

@router.callback_query(F.data == "btnstyle:buttons")
async def button_style_buttons(query: CallbackQuery) -> None:
    if not owner_only(query.from_user.id):
        await query.answer("فقط مالک ربات دسترسی دارد.", show_alert=True); return
    await load_button_styles()
    from app.bot.styled_keyboard import BUTTON_STYLES
    kb = InlineKeyboardBuilder()
    for key, label in BUTTON_CHOICES.items():
        current = STYLE_LABELS.get(BUTTON_STYLES.get(key), "↪️ رنگ گروه")
        kb.button(text=f"{label} · {current}", callback_data=f"btnstyle:pickb:{list(BUTTON_CHOICES).index(key)}")
    kb.button(text="🔙 بازگشت", callback_data="settings:button_styles"); kb.adjust(1)
    await query.message.edit_text("🔘 <b>انتخاب دکمه</b>\\nرنگ هر دکمه را جداگانه تنظیم کن:", reply_markup=kb.as_markup(), parse_mode="HTML")
    await query.answer()

@router.callback_query(F.data.startswith("btnstyle:pickg:"))
async def pick_group_style(query: CallbackQuery) -> None:
    if not owner_only(query.from_user.id):
        await query.answer("فقط مالک ربات دسترسی دارد.", show_alert=True); return
    key = query.data.rsplit(":", 1)[-1]
    if key not in GROUPS:
        await query.answer("گروه نامعتبر است.", show_alert=True); return
    await query.message.edit_text(f"رنگ پیش‌فرض گروه «{GROUPS[key]}» را انتخاب کن:", reply_markup=_style_keyboard("group", key))
    await query.answer()

@router.callback_query(F.data.startswith("btnstyle:pickb:"))
async def pick_individual_style(query: CallbackQuery) -> None:
    if not owner_only(query.from_user.id):
        await query.answer("فقط مالک ربات دسترسی دارد.", show_alert=True); return
    try:
        index = int(query.data.rsplit(":", 1)[-1]); key = list(BUTTON_CHOICES)[index]
    except (ValueError, IndexError):
        await query.answer("دکمه نامعتبر است.", show_alert=True); return
    await query.message.edit_text(f"رنگ اختصاصی دکمه «{BUTTON_CHOICES[key]}» را انتخاب کن:", reply_markup=_style_keyboard("button", key))
    await query.answer()

@router.callback_query(F.data.startswith("btnstyle:setg:"))
async def set_group_style(query: CallbackQuery) -> None:
    if not owner_only(query.from_user.id):
        await query.answer("فقط مالک ربات دسترسی دارد.", show_alert=True); return
    _, _, key, style = query.data.split(":")
    try: await save_button_style("group", key, style)
    except ValueError: await query.answer("تنظیم نامعتبر است.", show_alert=True); return
    await query.answer("رنگ گروه ذخیره شد. از این پس روی دکمه‌های جدید اعمال می‌شود.", show_alert=True)
    await button_style_groups(query)

@router.callback_query(F.data.startswith("btnstyle:setb:"))
async def set_individual_style(query: CallbackQuery) -> None:
    if not owner_only(query.from_user.id):
        await query.answer("فقط مالک ربات دسترسی دارد.", show_alert=True); return
    _, _, key, style = query.data.split(":")
    try: await save_button_style("button", key, style)
    except ValueError: await query.answer("تنظیم نامعتبر است.", show_alert=True); return
    await query.answer("رنگ اختصاصی دکمه ذخیره شد.", show_alert=True)
    await button_style_buttons(query)

@router.callback_query(F.data.startswith("btnstyle:inherit:"))
async def inherit_group_style(query: CallbackQuery) -> None:
    if not owner_only(query.from_user.id):
        await query.answer("فقط مالک ربات دسترسی دارد.", show_alert=True); return
    key = query.data.removeprefix("btnstyle:inherit:")
    try: await save_button_style("button", key, None)
    except ValueError: await query.answer("دکمه نامعتبر است.", show_alert=True); return
    await query.answer("رنگ گروه برای این دکمه فعال شد.", show_alert=True)
    await button_style_buttons(query)

@router.callback_query(F.data == "btnstyle:reset")
async def reset_button_styles(query: CallbackQuery) -> None:
    if not owner_only(query.from_user.id):
        await query.answer("فقط مالک ربات دسترسی دارد.", show_alert=True); return
    from sqlalchemy import delete
    from app.database.models import BotText
    from app.database.session import SessionLocal
    async with SessionLocal() as session:
        await session.execute(delete(BotText).where(BotText.key.like("button_style:%")))
        await session.commit()
    await load_button_styles()
    await query.answer("همه رنگ‌ها به حالت پیش‌فرض برگشتند.", show_alert=True)
    await button_styles_home(query)
