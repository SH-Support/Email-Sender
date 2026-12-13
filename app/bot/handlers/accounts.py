import json
from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from email_validator import EmailNotValidError, validate_email
from sqlalchemy import select
from aiosmtplib import SMTP

from app.bot.keyboards import section_menu
from app.core.config import settings
from app.core.security import encrypt_secret, decrypt_secret
from app.database.models import EmailAccount
from app.database.session import SessionLocal
from app.services.audit import write_audit
from aiogram.utils.keyboard import InlineKeyboardBuilder

router = Router()


class AddSMTP(StatesGroup):
    sender = State()
    password = State()


@router.callback_query(F.data == "account:add_smtp")
async def add_smtp_start(query: CallbackQuery, state: FSMContext) -> None:
    if query.from_user.id != settings.owner_telegram_id:
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    await state.clear()
    await state.set_state(AddSMTP.sender)
    await query.message.answer("آدرس جیمیل خودت را وارد کن.")
    await query.answer()


@router.message(AddSMTP.sender)
async def add_sender(message: Message, state: FSMContext) -> None:
    try:
        email = validate_email(message.text or "", check_deliverability=False).normalized
    except EmailNotValidError:
        await message.answer("ایمیل معتبر نیست. دوباره وارد کن.")
        return
    if not email.lower().endswith("@gmail.com"):
        await message.answer("فعلاً این روش فقط برای حساب‌های Gmail فعال است. یک آدرس @gmail.com وارد کن.")
        return
    await state.update_data(
        label=email,
        sender=email,
        host="smtp.gmail.com",
        port=465,
        ssl=True,
        username=email,
    )
    await state.set_state(AddSMTP.password)
    await message.answer(
        "حالا App Password شانزده‌کاراکتری گوگل را وارد کن. رمز اصلی جیمیل را نفرست.\n"
        "برای ساخت آن: https://myaccount.google.com/apppasswords"
    )


@router.message(AddSMTP.password)
async def add_password(message: Message, state: FSMContext) -> None:
    if message.from_user.id != settings.owner_telegram_id:
        return
    password = (message.text or "").replace(" ", "")
    try:
        await message.delete()
    except Exception:
        pass
    if len(password) != 16:
        await message.answer("App Password گوگل باید ۱۶ کاراکتر باشد. دوباره ارسال کن یا /cancel بزن.")
        return
    data = await state.get_data()
    smtp = SMTP(hostname=data["host"], port=data["port"], use_tls=True, start_tls=False, timeout=15)
    try:
        await smtp.connect()
        await smtp.login(data["username"], password)
        await smtp.quit()
    except Exception as exc:
        try:
            await smtp.quit()
        except Exception:
            pass
        await state.clear()
        await message.answer(
            f"❌ اتصال یا احراز هویت Gmail ناموفق بود: {type(exc).__name__}. "
            "حساب ذخیره نشد. اگر خطای اتصال/Timeout است، ممکن است Railway اتصال SMTP خروجی را محدود کرده باشد."
        )
        return
    credentials = json.dumps({"username": data["username"], "password": password})
    async with SessionLocal() as session:
        account = EmailAccount(
            label=data["label"], provider="smtp", sender_email=data["sender"],
            smtp_host=data["host"], smtp_port=data["port"], smtp_username=data["username"],
            use_starttls=False, use_ssl=True,
            encrypted_credentials=encrypt_secret(credentials), active=True,
        )
        session.add(account)
        await session.flush()
        await write_audit(session, actor=message.from_user.id, action="email_account.created", target_type="email_account", target_id=str(account.id))
        await session.commit()
    await state.clear()
    await message.answer("✅ حساب Gmail با موفقیت متصل و رمز آن به‌صورت رمزنگاری‌شده ذخیره شد.", reply_markup=section_menu("accounts"))


@router.callback_query(F.data == "account:list")
async def list_accounts(query: CallbackQuery) -> None:
    if query.from_user.id != settings.owner_telegram_id:
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    async with SessionLocal() as session:
        rows = list((await session.scalars(select(EmailAccount).order_by(EmailAccount.id.desc()))).all())
    body = "📮 <b>حساب‌های ایمیل</b>\n\n"
    body += "\n".join(f"{'🟢' if a.active else '⚪'} {a.label} — {a.sender_email} ({a.provider})" for a in rows) if rows else "هنوز حسابی ثبت نشده است."
    kb = InlineKeyboardBuilder()
    for account in rows:
        kb.button(text=f"🔌 تست {account.label[:20]}", callback_data=f"account:test:{account.id}")
        if account.active:
            kb.button(text=f"⏸ غیرفعال‌سازی {account.label[:18]}", callback_data=f"account:disable:{account.id}")
    kb.button(text="🔙 بازگشت", callback_data="menu:home")
    kb.adjust(1)
    await query.message.edit_text(body, reply_markup=kb.as_markup(), parse_mode="HTML")
    await query.answer()


@router.callback_query(F.data.startswith("account:test:"))
async def test_account(query: CallbackQuery) -> None:
    if query.from_user.id != settings.owner_telegram_id:
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    account_id = int(query.data.rsplit(":", 1)[1])
    async with SessionLocal() as session:
        account = await session.get(EmailAccount, account_id)
        if account is None or not account.active:
            await query.answer("حساب فعال پیدا نشد.", show_alert=True)
            return
        data = json.loads(decrypt_secret(account.encrypted_credentials))
        smtp = SMTP(hostname=account.smtp_host, port=account.smtp_port,
            use_tls=account.use_ssl, start_tls=account.use_starttls, timeout=15)
        try:
            await smtp.connect()
            await smtp.login(data["username"], data["password"])
            await smtp.quit()
            result = "اتصال و احراز هویت موفق بود."
        except Exception as exc:
            try:
                await smtp.quit()
            except Exception:
                pass
            result = f"اتصال ناموفق بود: {type(exc).__name__}"
    await query.message.answer(f"🔌 {account.label}: {result}")
    await query.answer()


@router.callback_query(F.data.startswith("account:disable:"))
async def disable_account(query: CallbackQuery) -> None:
    if query.from_user.id != settings.owner_telegram_id:
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    account_id = int(query.data.rsplit(":", 1)[1])
    async with SessionLocal() as session:
        account = await session.get(EmailAccount, account_id)
        if account is None:
            await query.answer("حساب پیدا نشد.", show_alert=True)
            return
        account.active = False
        await write_audit(session, actor=query.from_user.id, action="email_account.disabled",
            target_type="email_account", target_id=str(account_id))
        await session.commit()
    await query.message.answer(f"حساب #{account_id} غیرفعال شد.")
    await query.answer()


@router.message(F.text == "/cancel")
async def cancel_account(message: Message, state: FSMContext) -> None:
    if await state.get_state():
        await state.clear()
        await message.answer("عملیات لغو شد.")
