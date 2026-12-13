import json
from urllib.parse import urlparse

import httpx
from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from email_validator import EmailNotValidError, validate_email
from sqlalchemy import select
from app.bot.styled_keyboard import InlineKeyboardBuilder

from app.bot.keyboards import section_menu
from app.core.config import settings
from app.core.security import encrypt_secret, decrypt_secret
from app.database.models import EmailAccount
from app.database.session import SessionLocal
from app.services.audit import write_audit

router = Router()


class AddAppsScript(StatesGroup):
    sender = State()
    url = State()
    secret = State()


def valid_script_url(value: str) -> bool:
    parsed = urlparse(value.strip())
    return (
        parsed.scheme == "https"
        and parsed.netloc == "script.google.com"
        and parsed.path.startswith("/macros/s/")
        and parsed.path.endswith("/exec")
    )


async def call_apps_script(url: str, secret: str, *, to: str, subject: str, body: str) -> str:
    payload = {"key": secret, "to": to, "subject": subject, "body": body}
    async with httpx.AsyncClient(follow_redirects=True, timeout=35) as client:
        response = await client.post(url, json=payload)
        response.raise_for_status()
        try:
            result = response.json()
        except ValueError as exc:
            raise RuntimeError("Apps Script پاسخ قابل‌خواندن نداد؛ انتشار Web App را بررسی کن.") from exc
        if not result.get("success"):
            raise RuntimeError(str(result.get("error") or "Apps Script ارسال را تأیید نکرد."))
        return "apps-script"


@router.callback_query(F.data == "account:add_smtp")
async def add_account_start(query: CallbackQuery, state: FSMContext) -> None:
    if query.from_user.id != settings.owner_telegram_id:
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    await state.clear()
    await state.set_state(AddAppsScript.sender)
    await query.message.answer("آدرس Gmail که اسکریپت با همان حساب ساخته و منتشر شده را وارد کن.")
    await query.answer()


@router.message(AddAppsScript.sender)
async def add_sender(message: Message, state: FSMContext) -> None:
    try:
        email = validate_email(message.text or "", check_deliverability=False).normalized
    except EmailNotValidError:
        await message.answer("ایمیل معتبر نیست. دوباره وارد کن.")
        return
    if not email.lower().endswith("@gmail.com"):
        await message.answer("فعلاً فقط حساب Gmail پشتیبانی می‌شود. یک آدرس @gmail.com وارد کن.")
        return
    await state.update_data(label=email, sender=email)
    await state.set_state(AddAppsScript.url)
    await message.answer("حالا Web app URL اسکریپت را ارسال کن؛ همان آدرسی که به /exec ختم می‌شود.")


@router.message(AddAppsScript.url)
async def add_script_url(message: Message, state: FSMContext) -> None:
    url = (message.text or "").strip()
    if not valid_script_url(url):
        await message.answer("آدرس معتبر نیست. لینک Web app گوگل که با https://script.google.com/macros/s/ شروع و به /exec ختم می‌شود بفرست.")
        return
    await state.update_data(script_url=url)
    await state.set_state(AddAppsScript.secret)
    await message.answer("رمز SECRET_KEY که داخل کد Apps Script گذاشتی را بفرست. پیام پس از دریافت حذف می‌شود.")


@router.message(AddAppsScript.secret)
async def add_script_secret(message: Message, state: FSMContext) -> None:
    if message.from_user.id != settings.owner_telegram_id:
        return
    secret = (message.text or "").strip()
    try:
        await message.delete()
    except Exception:
        pass
    if len(secret) < 20:
        await message.answer("رمز باید حداقل ۲۰ کاراکتر باشد. دوباره بفرست یا /cancel بزن.")
        return
    data = await state.get_data()
    try:
        await call_apps_script(
            data["script_url"], secret, to=data["sender"],
            subject="Mail Commander connection test",
            body="Your Gmail Apps Script connection is working.",
        )
    except Exception as exc:
        await state.clear()
        await message.answer(
            f"❌ اتصال آزمایشی ناموفق بود: {type(exc).__name__}: {str(exc)[:250]}\n"
            "آدرس Web App، مقدار SECRET_KEY و دسترسی Anyone را بررسی کن. حساب ذخیره نشد."
        )
        return
    credentials = json.dumps({"script_url": data["script_url"], "secret": secret})
    async with SessionLocal() as session:
        account = EmailAccount(
            label=data["label"], provider="apps_script", sender_email=data["sender"],
            smtp_host=None, smtp_port=None, smtp_username=None,
            use_starttls=False, use_ssl=False,
            encrypted_credentials=encrypt_secret(credentials), active=True,
        )
        session.add(account)
        await session.flush()
        await write_audit(session, actor=message.from_user.id, action="email_account.created",
            target_type="email_account", target_id=str(account.id))
        await session.commit()
    await state.clear()
    await message.answer("✅ Gmail از طریق Google Apps Script متصل شد و یک ایمیل آزمایشی به آدرس خودت ارسال شد.", reply_markup=section_menu("accounts"))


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
        credentials = json.loads(decrypt_secret(account.encrypted_credentials))
        try:
            await call_apps_script(
                credentials["script_url"], credentials["secret"], to=account.sender_email,
                subject="Mail Commander connection test",
                body="Your Gmail Apps Script connection is working.",
            )
            result = "ایمیل آزمایشی ارسال شد."
        except Exception as exc:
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
