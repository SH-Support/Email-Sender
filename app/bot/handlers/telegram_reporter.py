from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select

from app.core.config import settings
from app.database.models import TelegramReportCase
from app.database.session import SessionLocal

router = Router()


class TelegramReportWizard(StatesGroup):
    target = State()
    violation = State()
    occurrence_count = State()
    details = State()


def owner_only(user_id: int) -> bool:
    return user_id == settings.owner_telegram_id


@router.callback_query(F.data == "telegram_report:create")
async def start_report(query: CallbackQuery, state: FSMContext) -> None:
    if not owner_only(query.from_user.id):
        await query.answer("فقط مالک ربات به این بخش دسترسی دارد.", show_alert=True)
        return
    await state.clear()
    await state.set_state(TelegramReportWizard.target)
    await query.message.answer("لینک یا آیدی عمومی حساب/کانال موردنظر را بفرستید.\nمثال: @username یا https://t.me/username")
    await query.answer()


@router.message(TelegramReportWizard.target)
async def receive_target(message: Message, state: FSMContext) -> None:
    if message.from_user is None or not owner_only(message.from_user.id):
        return
    target = (message.text or "").strip()
    if not target or len(target) > 255 or not (target.startswith("@") or "t.me/" in target):
        await message.answer("آیدی یا لینک معتبر عمومی بفرستید؛ مثل @username یا https://t.me/username")
        return
    await state.update_data(target=target)
    await state.set_state(TelegramReportWizard.violation)
    await message.answer("نوع تخلف را توضیح دهید (مثلاً جعل هویت، کلاهبرداری یا تهدید).")


@router.message(TelegramReportWizard.violation)
async def receive_violation(message: Message, state: FSMContext) -> None:
    if message.from_user is None or not owner_only(message.from_user.id):
        return
    violation = (message.text or "").strip()
    if len(violation) < 3 or len(violation) > 300:
        await message.answer("نوع تخلف باید بین ۳ تا ۳۰۰ نویسه باشد.")
        return
    await state.update_data(violation=violation)
    await state.set_state(TelegramReportWizard.occurrence_count)
    await message.answer("چند مورد/رخداد مستند برای این پرونده ثبت می‌کنی؟ عددی بین ۱ تا ۱۰۰۰ بفرست.\nاین عدد فقط برای مستندسازی است و تعداد ارسال گزارش نیست.")


@router.message(TelegramReportWizard.occurrence_count)
async def receive_occurrence_count(message: Message, state: FSMContext) -> None:
    if message.from_user is None or not owner_only(message.from_user.id):
        return
    try:
        count = int((message.text or "").strip())
    except ValueError:
        await message.answer("فقط عدد صحیح بفرست.")
        return
    if not 1 <= count <= 1000:
        await message.answer("عدد باید بین ۱ تا ۱۰۰۰ باشد.")
        return
    await state.update_data(occurrence_count=count)
    await state.set_state(TelegramReportWizard.details)
    await message.answer("شرح دقیق اتفاق و مدارک موجود را بنویس. اطلاعات حساس یا رمز عبور ارسال نکن.")


@router.message(TelegramReportWizard.details)
async def receive_details(message: Message, state: FSMContext) -> None:
    if message.from_user is None or not owner_only(message.from_user.id):
        return
    details = (message.text or "").strip()
    if len(details) < 10 or len(details) > 4000:
        await message.answer("شرح باید بین ۱۰ تا ۴۰۰۰ نویسه باشد.")
        return
    data = await state.get_data()
    async with SessionLocal() as session:
        case = TelegramReportCase(
            reporter_telegram_id=message.from_user.id,
            target=data["target"],
            violation_type=data["violation"],
            occurrence_count=data["occurrence_count"],
            details=details,
            status="draft",
        )
        session.add(case)
        await session.commit()
        await session.refresh(case)
        case_id = case.id
    await state.clear()
    await message.answer(
        "✅ پرونده مستندات ذخیره شد.\n\n"
        f"شناسه پرونده: #{case_id}\n"
        f"هدف: {data['target']}\n"
        f"نوع تخلف: {data['violation']}\n"
        f"تعداد رخدادهای ثبت‌شده: {data['occurrence_count']}\n\n"
        "این بخش گزارش را برای بررسی و ارسال از مسیر رسمی تلگرام آماده می‌کند؛ "
        "هیچ گزارش خودکاری ارسال نشده است.",
    )


@router.callback_query(F.data == "telegram_report:list")
async def list_reports(query: CallbackQuery) -> None:
    if not owner_only(query.from_user.id):
        await query.answer("فقط مالک ربات به این بخش دسترسی دارد.", show_alert=True)
        return
    async with SessionLocal() as session:
        cases = list((await session.scalars(
            select(TelegramReportCase).order_by(TelegramReportCase.id.desc()).limit(10)
        )).all())
    if not cases:
        body = "هنوز پرونده‌ای ثبت نشده است."
    else:
        body = "📋 آخرین پرونده‌های مستند\n\n" + "\n".join(
            f"#{case.id} · {case.target} · {case.violation_type[:50]} · {case.occurrence_count} رخداد"
            for case in cases
        )
    await query.message.answer(body)
    await query.answer()


@router.message(F.text == "/cancel")
async def cancel_report(message: Message, state: FSMContext) -> None:
    if await state.get_state() in {
        TelegramReportWizard.target.state,
        TelegramReportWizard.violation.state,
        TelegramReportWizard.occurrence_count.state,
        TelegramReportWizard.details.state,
    }:
        await state.clear()
        await message.answer("ثبت پرونده لغو شد.")
