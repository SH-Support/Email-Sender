from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select

from app.core.config import settings
from app.database.models import BotText
from app.database.session import SessionLocal

router = Router()

DEFAULT_TEXTS = {
    "welcome": ("پیام خوشامدگویی", "✉️ <b>Mail Commander</b>\n\nبه مرکز مدیریت خوش آمدید. از منوی زیر بخش موردنظر را انتخاب کنید.\nارسال فقط برای گیرندگان دارای رضایت معتبر و پس از تأیید صریح مجاز است."),
    "home": ("توضیح منوی اصلی", "✉️ <b>Mail Commander</b>\nمدیریت سامانه ارسال ایمیل"),
    "dashboard": ("متن داشبورد", "📊 <b>داشبورد</b>\n\nآمار و وضعیت سامانه در این بخش نمایش داده می‌شود."),
    "help": ("متن راهنما", "📖 <b>راهنما</b>\n\nاز منوی اصلی بخش موردنظر را انتخاب کنید. برای ارسال، فقط گیرندگان دارای رضایت معتبر را انتخاب کنید."),
    "accounts": ("توضیح حساب‌های ایمیل", "📮 <b>مدیریت حساب‌های ایمیل</b>\n\nحساب‌های فرستنده را مدیریت کنید."),
    "recipients": ("توضیح گیرندگان", "👥 <b>مدیریت گیرندگان</b>\n\nفقط گیرندگانی که رضایت معتبر داده‌اند مجاز به دریافت ایمیل هستند."),
    "campaigns": ("توضیح کمپین‌ها", "📨 <b>مدیریت کمپین‌ها</b>\n\nکمپین‌ها را ایجاد و پس از بازبینی تأیید کنید."),
    "templates": ("توضیح قالب‌ها", "🗂 <b>مدیریت قالب‌ها</b>\n\nقالب‌های ایمیل را مدیریت کنید."),
    "reports": ("توضیح گزارش‌ها", "📈 <b>گزارش‌ها</b>\n\nگزارش عملکرد ارسال‌ها در این بخش قرار دارد."),
    "settings": ("توضیح تنظیمات", "⚙️ <b>تنظیمات</b>\n\nتنظیمات ارسال را مدیریت کنید."),
    "security": ("توضیح امنیت", "🛡 <b>امنیت و مدیران</b>\n\nمدیریت دسترسی‌ها و گزارش فعالیت."),
}

class TextEditor(StatesGroup):
    waiting_value = State()

def _menu():
    kb = InlineKeyboardBuilder()
    for key, (label, _) in DEFAULT_TEXTS.items():
        kb.button(text=label, callback_data=f"textedit:pick:{key}")
    kb.button(text="🔙 بازگشت", callback_data="menu:home")
    kb.adjust(1)
    return kb.as_markup()

def _actions(key: str):
    kb = InlineKeyboardBuilder()
    kb.button(text="✏️ ویرایش", callback_data=f"textedit:edit:{key}")
    kb.button(text="♻️ بازگردانی پیش‌فرض", callback_data=f"textedit:reset:{key}")
    kb.button(text="🔙 فهرست متن‌ها", callback_data="textedit:list")
    kb.adjust(1)
    return kb.as_markup()

async def get_bot_text(key: str) -> str:
    default = DEFAULT_TEXTS.get(key)
    if not default:
        return ""
    async with SessionLocal() as session:
        row = await session.scalar(select(BotText).where(BotText.key == key))
        return row.value if row else default[1]

@router.callback_query(F.data == "textedit:list")
async def list_texts(query: CallbackQuery, state: FSMContext):
    if query.from_user.id != settings.owner_telegram_id:
        await query.answer("فقط مالک دسترسی دارد.", show_alert=True)
        return
    await state.clear()
    await query.message.edit_text("📝 <b>مدیریت متن‌های ربات</b>\nمتنی را برای مشاهده یا ویرایش انتخاب کنید:", reply_markup=_menu(), parse_mode="HTML")
    await query.answer()

@router.callback_query(F.data.startswith("textedit:pick:"))
async def pick_text(query: CallbackQuery):
    if query.from_user.id != settings.owner_telegram_id:
        await query.answer("فقط مالک دسترسی دارد.", show_alert=True)
        return
    key = query.data.rsplit(":", 1)[-1]
    if key not in DEFAULT_TEXTS:
        await query.answer("متن پیدا نشد.", show_alert=True)
        return
    value = await get_bot_text(key)
    label = DEFAULT_TEXTS[key][0]
    await query.message.edit_text(f"📝 <b>{label}</b>\n\n<pre>{value[:3000]}</pre>", reply_markup=_actions(key), parse_mode="HTML")
    await query.answer()

@router.callback_query(F.data.startswith("textedit:edit:"))
async def edit_text(query: CallbackQuery, state: FSMContext):
    if query.from_user.id != settings.owner_telegram_id:
        await query.answer("فقط مالک دسترسی دارد.", show_alert=True)
        return
    key = query.data.rsplit(":", 1)[-1]
    if key not in DEFAULT_TEXTS:
        await query.answer("متن پیدا نشد.", show_alert=True)
        return
    await state.set_state(TextEditor.waiting_value)
    await state.update_data(text_key=key)
    await query.message.answer(f"متن جدید برای «{DEFAULT_TEXTS[key][0]}» را در یک پیام بفرست. برای لغو /cancel را بفرست.")
    await query.answer()

@router.message(TextEditor.waiting_value)
async def save_text(message: Message, state: FSMContext):
    if message.from_user is None or message.from_user.id != settings.owner_telegram_id:
        await state.clear()
        return
    if message.text == "/cancel":
        await state.clear()
        await message.answer("ویرایش لغو شد.")
        return
    value = (message.text or "").strip()
    if not value:
        await message.answer("متن خالی قابل ذخیره نیست. دوباره ارسال کن.")
        return
    if len(value) > 3900:
        await message.answer("متن بیش از حد طولانی است. حداکثر ۳۹۰۰ نویسه بفرست.")
        return
    data = await state.get_data()
    key = data.get("text_key")
    if key not in DEFAULT_TEXTS:
        await state.clear()
        await message.answer("کلید متن معتبر نیست.")
        return
    async with SessionLocal() as session:
        row = await session.scalar(select(BotText).where(BotText.key == key))
        if row:
            row.value = value
        else:
            session.add(BotText(key=key, value=value))
        await session.commit()
    await state.clear()
    await message.answer("✅ متن با موفقیت ذخیره شد. از این پس نسخه جدید استفاده می‌شود.", reply_markup=_actions(key))

@router.callback_query(F.data.startswith("textedit:reset:"))
async def reset_text(query: CallbackQuery):
    if query.from_user.id != settings.owner_telegram_id:
        await query.answer("فقط مالک دسترسی دارد.", show_alert=True)
        return
    key = query.data.rsplit(":", 1)[-1]
    if key not in DEFAULT_TEXTS:
        await query.answer("متن پیدا نشد.", show_alert=True)
        return
    async with SessionLocal() as session:
        row = await session.scalar(select(BotText).where(BotText.key == key))
        if row:
            await session.delete(row)
            await session.commit()
    await query.message.edit_text(f"♻️ متن «{DEFAULT_TEXTS[key][0]}» به حالت پیش‌فرض برگشت.", reply_markup=_actions(key))
    await query.answer()
