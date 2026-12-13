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
    label = State()
    sender = State()
    host = State()
    port = State()
    username = State()
    password = State()


@router.callback_query(F.data == "account:add_smtp")
async def add_smtp_start(query: CallbackQuery, state: FSMContext) -> None:
    if query.from_user.id != settings.owner_telegram_id:
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    await state.clear()
    await state.set_state(AddSMTP.label)
    await query.message.answer("یک نام برای این حساب وارد کنید (مثلاً Gmail اصلی).")
    await query.answer()


@router.message(AddSMTP.label)
async def add_label(message: Message, state: FSMContext) -> None:
    label = (message.text or "").strip()
    if not 2 <= len(label) <= 100:
        await message.answer("نام باید بین ۲ تا ۱۰۰ نویسه باشد.")
        return
    await state.update_data(label=label)
    await state.set_state(AddSMTP.sender)
    await message.answer("آدرس ایمیل فرستنده را وارد کنید.")


@router.message(AddSMTP.sender)
async def add_sender(message: Message, state: FSMContext) -> None:
    try:
        email = validate_email(message.text or "", check_deliverability=False).normalized
    except EmailNotValidError:
        await message.answer("ایمیل معتبر نیست. دوباره وارد کنید.")
        return
    await state.update_data(sender=email)
    await state.set_state(AddSMTP.host)
    await message.answer("آدرس سرور SMTP را وارد کنید (مثلاً smtp.gmail.com).")


@router.message(AddSMTP.host)
async def add_host(message: Message, state: FSMContext) -> None:
    host = (message.text or "").strip()
    if not host or len(host) > 255 or any(ch.isspace() for ch in host):
        await message.answer("آدرس سرور معتبر نیست.")
        return
    await state.update_data(host=host)
    await state.set_state(AddSMTP.port)
    await message.answer("پورت SMTP را وارد کنید (معمولاً 587 یا 465).")


@router.message(AddSMTP.port)
async def add_port(message: Message, state: FSMContext) -> None:
    try:
        port = int(message.text or "")
        if not 1 <= port <= 65535:
            raise ValueError
    except ValueError:
        await message.answer("پورت باید عددی بین ۱ تا ۶۵۵۳۵ باشد.")
        return
    await state.update_data(port=port, ssl=(port == 465))
    await state.set_state(AddSMTP.username)
    await message.answer("نام کاربری SMTP را وارد کنید (معمولاً همان ایمیل).")


@router.message(AddSMTP.username)
async def add_username(message: Message, state: FSMContext) -> None:
    username = (message.text or "").strip()
    if not username:
        await message.answer("نام کاربری خالی است.")
        return
    await state.update_data(username=username)
    await state.set_state(AddSMTP.password)
    await message.answer("رمز اختصاصی برنامه یا SMTP credential را ارسال کنید؛ رمز اصلی ایمیل را وارد نکنید. پیام رمز پس از دریافت حذف خواهد شد.")


@router.message(AddSMTP.password)
async def add_password(message: Message, state: FSMContext) -> None:
    if message.from_user.id != settings.owner_telegram_id:
        return
    password = message.text or ""
    try:
        await message.delete()
    except Exception:
        pass
    if len(password) < 8:
        await message.answer("رمز واردشده کوتاه است؛ دوباره ارسال کنید یا /cancel بزنید.")
        return
    data = await state.get_data()
    smtp = SMTP(hostname=data["host"], port=data["port"], use_tls=data["ssl"], start_tls=not data["ssl"], timeout=15)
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
        await message.answer(f"❌ اتصال یا احراز هویت SMTP ناموفق بود: {type(exc).__name__}. اطلاعات حساب ذخیره نشد.")
        return
    credentials = json.dumps({"username": data["username"], "password": password})
    async with SessionLocal() as session:
        account = EmailAccount(
            label=data["label"], provider="smtp", sender_email=data["sender"],
            smtp_host=data["host"], smtp_port=data["port"], smtp_username=data["username"],
            use_starttls=not data["ssl"], use_ssl=data["ssl"],
            encrypted_credentials=encrypt_secret(credentials), active=True,
        )
        session.add(account)
        await session.flush()
        await write_audit(session, actor=message.from_user.id, action="email_account.created", target_type="email_account", target_id=str(account.id))
        await session.commit()
    await state.clear()
    await message.answer("✅ اتصال SMTP تأیید شد و حساب با رمزنگاری ذخیره شد.", reply_markup=section_menu("accounts"))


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
