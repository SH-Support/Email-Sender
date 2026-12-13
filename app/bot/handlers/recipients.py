import csv
import io
import secrets
from datetime import datetime, timezone
from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from email_validator import EmailNotValidError, validate_email
from sqlalchemy import select
from app.bot.keyboards import section_menu
from app.core.config import settings
from app.database.models import Recipient
from app.database.session import SessionLocal
from app.services.audit import write_audit
from app.services.permissions import has_permission

router = Router()

class AddRecipient(StatesGroup):
    email = State()
    consent = State()
    csv_upload = State()

@router.callback_query(F.data == "recipient:add")
async def begin_add(query: CallbackQuery, state: FSMContext) -> None:
    if not await has_permission(query.from_user.id, "recipients"):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    await state.set_state(AddRecipient.email)
    await query.message.answer("ایمیل گیرنده را بفرستید. فقط آدرس‌هایی را وارد کنید که اجازه دریافت ایمیل داده‌اند.")
    await query.answer()

@router.message(AddRecipient.email)
async def receive_email(message: Message, state: FSMContext) -> None:
    try:
        email = validate_email(message.text or "", check_deliverability=False).normalized
    except EmailNotValidError:
        await message.answer("آدرس ایمیل معتبر نیست. دوباره ارسال کنید یا /cancel بزنید.")
        return
    await state.update_data(email=email)
    await state.set_state(AddRecipient.consent)
    await message.answer("منبع رضایت این گیرنده را بنویسید (مثلاً فرم ثبت‌نام سایت یا درخواست کتبی). بدون ثبت منبع، گیرنده اضافه نمی‌شود.")

@router.message(AddRecipient.consent)
async def receive_consent(message: Message, state: FSMContext) -> None:
    if message.from_user is None or not await has_permission(message.from_user.id, "recipients"):
        return
    source = (message.text or "").strip()
    if len(source) < 3:
        await message.answer("منبع رضایت باید مشخص باشد. دوباره بنویسید.")
        return
    data = await state.get_data()
    async with SessionLocal() as session:
        recipient = await session.scalar(select(Recipient).where(Recipient.email == data["email"]))
        if recipient is None:
            recipient = Recipient(email=data["email"], consented=True, unsubscribed=False,
                consent_source=source[:200], consented_at=datetime.now(timezone.utc),
                unsubscribe_token=secrets.token_urlsafe(32))
            session.add(recipient)
        else:
            recipient.consented = True
            recipient.unsubscribed = False
            recipient.consent_source = source[:200]
            recipient.consented_at = datetime.now(timezone.utc)
        await write_audit(session, actor=message.from_user.id, action="recipient.consent_recorded",
            target_type="recipient", target_id=data["email"])
        await session.commit()
    await state.clear()
    await message.answer(f"✅ گیرنده {data['email']} با ثبت منبع رضایت ذخیره شد.", reply_markup=section_menu("recipients"))

@router.callback_query(F.data == "recipient:list")
async def list_recipients(query: CallbackQuery) -> None:
    if not await has_permission(query.from_user.id, "recipients"):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    async with SessionLocal() as session:
        rows = list((await session.scalars(select(Recipient).order_by(Recipient.id.desc()).limit(15))).all())
    if not rows:
        body = "هنوز گیرنده‌ای ثبت نشده است."
    else:
        body = "👥 <b>آخرین گیرندگان</b>\n\n" + "\n".join(
            f"{'✅' if r.consented and not r.unsubscribed else '⛔'} {r.email}" for r in rows)
    await query.message.edit_text(body, reply_markup=section_menu("recipients"), parse_mode="HTML")
    await query.answer()

@router.callback_query(F.data == "recipient:import")
async def begin_import(query: CallbackQuery, state: FSMContext) -> None:
    if not await has_permission(query.from_user.id, "recipients"):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    await state.set_state(AddRecipient.csv_upload)
    await query.message.answer("CSV با ستون‌های email, consented, consent_source و ستون اختیاری name ارسال کنید. فقط ردیف‌های دارای رضایت صریح و منبع مشخص وارد می‌شوند.")
    await query.answer()

@router.message(AddRecipient.csv_upload, F.document)
async def import_csv(message: Message, state: FSMContext) -> None:
    if message.from_user is None or message.from_user.id != settings.owner_telegram_id:
        return
    if message.document.file_size and message.document.file_size > 2_000_000:
        await message.answer("حداکثر حجم CSV دو مگابایت است.")
        return
    stream = io.BytesIO()
    await message.bot.download(message.document, destination=stream)
    try:
        reader = csv.DictReader(io.StringIO(stream.getvalue().decode("utf-8-sig")))
        if not {"email", "consented", "consent_source"}.issubset(set(reader.fieldnames or [])):
            raise ValueError("ستون‌های email, consented, consent_source الزامی هستند.")
        accepted = skipped = 0
        async with SessionLocal() as session:
            for row in reader:
                if (row.get("consented") or "").strip().lower() not in {"true", "1", "yes"}:
                    skipped += 1
                    continue
                source = (row.get("consent_source") or "").strip()
                if len(source) < 3:
                    skipped += 1
                    continue
                try:
                    email = validate_email(row.get("email", ""), check_deliverability=False).normalized
                except EmailNotValidError:
                    skipped += 1
                    continue
                recipient = await session.scalar(select(Recipient).where(Recipient.email == email))
                if recipient is not None and recipient.unsubscribed:
                    skipped += 1
                    continue
                if recipient is None:
                    recipient = Recipient(email=email, unsubscribe_token=secrets.token_urlsafe(32))
                    session.add(recipient)
                recipient.display_name = (row.get("name") or "")[:200] or None
                recipient.consented = True
                recipient.consent_source = source[:200]
                recipient.consented_at = datetime.now(timezone.utc)
                accepted += 1
            await write_audit(session, actor=message.from_user.id, action="recipients.csv_imported",
                details={"accepted": accepted, "skipped": skipped})
            await session.commit()
    except (UnicodeDecodeError, csv.Error, ValueError) as exc:
        await message.answer(f"فایل CSV قابل پردازش نیست: {exc}")
        return
    await state.clear()
    await message.answer(f"✅ ورود CSV انجام شد.\nثبت یا به‌روزرسانی: {accepted}\nردشده: {skipped}",
        reply_markup=section_menu("recipients"))

@router.callback_query(F.data == "recipient:export")
async def export_csv(query: CallbackQuery) -> None:
    if not await has_permission(query.from_user.id, "recipients"):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    async with SessionLocal() as session:
        rows = list((await session.scalars(select(Recipient).order_by(Recipient.id))).all())
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["email", "name", "consented", "unsubscribed", "consent_source", "consented_at"])
    for row in rows:
        writer.writerow([row.email, row.display_name or "", row.consented, row.unsubscribed,
            row.consent_source or "", row.consented_at.isoformat() if row.consented_at else ""])
    file = BufferedInputFile(output.getvalue().encode("utf-8-sig"), filename="recipients.csv")
    await query.message.answer_document(file, caption="خروجی گیرندگان")
    await query.answer()

@router.message(F.text == "/cancel")
async def cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("عملیات لغو شد.")
