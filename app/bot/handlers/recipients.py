import secrets
from datetime import datetime, timezone
from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from email_validator import EmailNotValidError, validate_email
from sqlalchemy import select
from app.bot.keyboards import section_menu
from app.core.config import settings
from app.database.models import Recipient
from app.database.session import SessionLocal
from app.services.audit import write_audit

router = Router()


class AddRecipient(StatesGroup):
    email = State()
    consent = State()


@router.callback_query(F.data == "recipient:add")
async def begin_add(query: CallbackQuery, state: FSMContext) -> None:
    if query.from_user.id != settings.owner_telegram_id:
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
    if message.from_user.id != settings.owner_telegram_id:
        return
    source = (message.text or "").strip()
    if len(source) < 3:
        await message.answer("منبع رضایت باید مشخص باشد. دوباره بنویسید.")
        return
    data = await state.get_data()
    async with SessionLocal() as session:
        recipient = await session.scalar(select(Recipient).where(Recipient.email == data["email"]))
        if recipient is None:
            recipient = Recipient(
                email=data["email"], consented=True, unsubscribed=False,
                consent_source=source[:200], consented_at=datetime.now(timezone.utc),
                unsubscribe_token=secrets.token_urlsafe(32),
            )
            session.add(recipient)
        else:
            recipient.consented = True
            recipient.unsubscribed = False
            recipient.consent_source = source[:200]
            recipient.consented_at = datetime.now(timezone.utc)
        await write_audit(session, actor=message.from_user.id, action="recipient.consent_recorded", target_type="recipient", target_id=data["email"])
        await session.commit()
    await state.clear()
    await message.answer(f"✅ گیرنده {data['email']} با ثبت منبع رضایت ذخیره شد.", reply_markup=section_menu("recipients"))


@router.callback_query(F.data == "recipient:list")
async def list_recipients(query: CallbackQuery) -> None:
    if query.from_user.id != settings.owner_telegram_id:
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    async with SessionLocal() as session:
        rows = list((await session.scalars(select(Recipient).order_by(Recipient.id.desc()).limit(15))).all())
    if not rows:
        body = "هنوز گیرنده‌ای ثبت نشده است."
    else:
        body = "👥 <b>آخرین گیرندگان</b>\n\n" + "\n".join(
            f"{'✅' if r.consented and not r.unsubscribed else '⛔'} {r.email}" for r in rows
        )
    await query.message.edit_text(body, reply_markup=section_menu("recipients"), parse_mode="HTML")
    await query.answer()


@router.message(F.text == "/cancel")
async def cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("عملیات لغو شد.")
