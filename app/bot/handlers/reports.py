from aiogram import Router, F
from aiogram.types import CallbackQuery
from sqlalchemy import func, select

from app.bot.keyboards import section_menu
from app.services.permissions import has_permission
from app.database.models import Campaign, Delivery, Recipient
from app.database.session import SessionLocal

router = Router()


@router.callback_query(F.data == "report:summary")
async def report_summary(query: CallbackQuery) -> None:
    if not await has_permission(query.from_user.id, "reports"):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    async with SessionLocal() as session:
        recipient_count = await session.scalar(select(func.count()).select_from(Recipient))
        eligible_count = await session.scalar(select(func.count()).select_from(Recipient).where(
            Recipient.consented.is_(True), Recipient.unsubscribed.is_(False), Recipient.consent_source.is_not(None)))
        campaign_count = await session.scalar(select(func.count()).select_from(Campaign))
        status_rows = (await session.execute(
            select(Delivery.status, func.count()).group_by(Delivery.status)
        )).all()
    counts = {status: count for status, count in status_rows}
    body = (
        "📈 <b>گزارش کلی</b>\n\n"
        f"👥 کل گیرندگان: {recipient_count or 0}\n"
        f"✅ واجد شرایط ارسال: {eligible_count or 0}\n"
        f"📨 کل کمپین‌ها: {campaign_count or 0}\n\n"
        f"ارسال‌شده: {counts.get('sent', 0)}\n"
        f"در صف: {counts.get('queued', 0)}\n"
        f"ناموفق: {counts.get('failed', 0)}\n"
        f"ردشده: {counts.get('skipped', 0)}\n"
        f"نامشخص: {counts.get('uncertain', 0)}"
    )
    await query.message.edit_text(body, reply_markup=section_menu("reports"), parse_mode="HTML")
    await query.answer()


@router.callback_query(F.data == "report:errors")
async def report_errors(query: CallbackQuery) -> None:
    if not await has_permission(query.from_user.id, "reports"):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    async with SessionLocal() as session:
        rows = list((await session.scalars(
            select(Delivery).where(Delivery.status == "failed").order_by(Delivery.id.desc()).limit(10)
        )).all())
    body = "🧾 <b>آخرین خطاهای ارسال</b>\n\n"
    body += "\n".join(f"Delivery #{row.id} · campaign #{row.campaign_id} · {row.error_code or 'unknown'}" for row in rows) if rows else "خطای ارسالی ثبت نشده است."
    await query.message.edit_text(body, reply_markup=section_menu("reports"), parse_mode="HTML")
    await query.answer()
