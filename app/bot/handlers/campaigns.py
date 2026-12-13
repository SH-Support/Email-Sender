from datetime import datetime, timezone
from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select, func

from app.bot.keyboards import section_menu
from app.core.config import settings
from app.database.models import Campaign, CampaignStatus, Delivery, EmailAccount, Recipient
from app.database.session import SessionLocal
from app.services.audit import write_audit
from app.workers.tasks import send_campaign

router = Router()


class CampaignWizard(StatesGroup):
    name = State()
    subject = State()
    body = State()


@router.callback_query(F.data == "campaign:create")
async def start_campaign(query: CallbackQuery, state: FSMContext) -> None:
    if query.from_user.id != settings.owner_telegram_id:
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    async with SessionLocal() as session:
        accounts = list((await session.scalars(select(EmailAccount).where(
            EmailAccount.active.is_(True)).order_by(EmailAccount.id))).all())
    if not accounts:
        await query.message.answer("ابتدا از بخش حساب‌های ایمیل یک حساب SMTP متصل کنید.")
        await query.answer()
        return
    kb = InlineKeyboardBuilder()
    for account in accounts:
        kb.button(text=f"{account.label} · {account.sender_email}", callback_data=f"campaign:account:{account.id}")
    kb.button(text="🔙 بازگشت", callback_data="menu:campaigns")
    kb.adjust(1)
    await state.clear()
    await query.message.answer("حساب فرستنده کمپین را انتخاب کنید:", reply_markup=kb.as_markup())
    await query.answer()


@router.callback_query(F.data.startswith("campaign:account:"))
async def choose_account(query: CallbackQuery, state: FSMContext) -> None:
    if query.from_user.id != settings.owner_telegram_id:
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    try:
        account_id = int(query.data.rsplit(":", 1)[1])
    except ValueError:
        await query.answer("حساب نامعتبر است", show_alert=True)
        return
    async with SessionLocal() as session:
        account = await session.scalar(select(EmailAccount).where(
            EmailAccount.id == account_id, EmailAccount.active.is_(True)))
    if account is None:
        await query.answer("حساب پیدا نشد", show_alert=True)
        return
    await state.update_data(account_id=account_id)
    await state.set_state(CampaignWizard.name)
    await query.message.answer("نام کمپین را وارد کنید:")
    await query.answer()


@router.message(CampaignWizard.name)
async def campaign_name(message: Message, state: FSMContext) -> None:
    name = (message.text or "").strip()
    if not 2 <= len(name) <= 160:
        await message.answer("نام کمپین باید بین ۲ تا ۱۶۰ نویسه باشد.")
        return
    await state.update_data(name=name)
    await state.set_state(CampaignWizard.subject)
    await message.answer("موضوع ایمیل (Subject) را وارد کنید:")


@router.message(CampaignWizard.subject)
async def campaign_subject(message: Message, state: FSMContext) -> None:
    subject = (message.text or "").strip()
    if not subject or len(subject) > 998:
        await message.answer("موضوع ایمیل خالی یا بیش از حد طولانی است.")
        return
    await state.update_data(subject=subject)
    await state.set_state(CampaignWizard.body)
    await message.answer("متن ساده ایمیل را ارسال کنید. برای لغو /cancel را بفرستید.")


@router.message(CampaignWizard.body)
async def campaign_body(message: Message, state: FSMContext) -> None:
    if message.from_user is None or message.from_user.id != settings.owner_telegram_id:
        return
    body = (message.text or "").strip()
    if not body or len(body) > 100000:
        await message.answer("متن کمپین خالی یا بیش از حد طولانی است.")
        return
    data = await state.get_data()
    async with SessionLocal() as session:
        campaign = Campaign(name=data["name"], account_id=data["account_id"],
            subject=data["subject"], text_body=body, status=CampaignStatus.DRAFT)
        session.add(campaign)
        await session.flush()
        await write_audit(session, actor=message.from_user.id, action="campaign.draft_created",
            target_type="campaign", target_id=str(campaign.id))
        campaign_id = campaign.id
        await session.commit()
    await state.clear()
    kb = InlineKeyboardBuilder()
    kb.button(text="🔍 بررسی و پیش‌نمایش", callback_data=f"campaign:review:{campaign_id}")
    kb.button(text="🔙 بازگشت", callback_data="menu:campaigns")
    kb.adjust(1)
    await message.answer(
        f"📝 پیش‌نویس کمپین #{campaign_id} ذخیره شد.\nموضوع: {data['subject']}\n"
        "برای بررسی تعداد گیرندگان واجد شرایط و مشاهده پیش‌نمایش، دکمه زیر را بزنید. هنوز ایمیلی ارسال نشده.",
        reply_markup=kb.as_markup())


@router.callback_query(F.data.startswith("campaign:review:"))
async def review_campaign(query: CallbackQuery) -> None:
    if query.from_user.id != settings.owner_telegram_id:
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    campaign_id = int(query.data.rsplit(":", 1)[1])
    async with SessionLocal() as session:
        campaign = await session.get(Campaign, campaign_id)
        if campaign is None:
            await query.answer("کمپین پیدا نشد", show_alert=True)
            return
        account = await session.get(EmailAccount, campaign.account_id)
        count = await session.scalar(select(func.count()).select_from(Recipient).where(
            Recipient.consented.is_(True), Recipient.unsubscribed.is_(False)))
    preview = campaign.text_body[:700]
    body = (
        f"🔍 <b>بررسی کمپین #{campaign.id}</b>\n\n"
        f"نام: {campaign.name}\nفرستنده: {account.sender_email if account else 'ناموجود'}\n"
        f"موضوع: {campaign.subject}\nگیرندگان واجد شرایط: <b>{count or 0}</b>\n"
        f"وضعیت: {campaign.status.value}\n\n"
        f"<pre>{preview}</pre>\n\n"
        "تأیید نهایی، ارسال واقعی به تمام گیرندگان دارای رضایت معتبر را در صف قرار می‌دهد."
    )
    kb = InlineKeyboardBuilder()
    if campaign.status == CampaignStatus.DRAFT:
        kb.button(text="✅ تأیید نهایی و شروع ارسال", callback_data=f"campaign:approve:{campaign.id}")
    kb.button(text="🔙 بازگشت", callback_data="menu:campaigns")
    kb.adjust(1)
    await query.message.answer(body, reply_markup=kb.as_markup(), parse_mode="HTML")
    await query.answer()


@router.callback_query(F.data.startswith("campaign:approve:"))
async def approve_campaign(query: CallbackQuery) -> None:
    if query.from_user.id != settings.owner_telegram_id:
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    if not settings.public_base_url:
        await query.answer("ابتدا PUBLIC_BASE_URL با HTTPS را تنظیم کنید.", show_alert=True)
        return
    campaign_id = int(query.data.rsplit(":", 1)[1])
    async with SessionLocal() as session:
        campaign = await session.get(Campaign, campaign_id)
        if campaign is None or campaign.status != CampaignStatus.DRAFT:
            await query.answer("این پیش‌نویس دیگر قابل تأیید نیست.", show_alert=True)
            return
        account = await session.get(EmailAccount, campaign.account_id)
        if account is None or not account.active:
            await query.answer("حساب فرستنده فعال نیست.", show_alert=True)
            return
        recipients = list((await session.scalars(select(Recipient).where(
            Recipient.consented.is_(True), Recipient.unsubscribed.is_(False)).order_by(Recipient.id))).all())
        if not recipients:
            await query.answer("گیرنده واجد شرایطی وجود ندارد.", show_alert=True)
            return
        if len(recipients) > settings.max_recipients_per_campaign:
            await query.answer(f"تعداد گیرندگان از سقف {settings.max_recipients_per_campaign} بیشتر است.", show_alert=True)
            return
        for recipient in recipients:
            session.add(Delivery(
                campaign_id=campaign.id, recipient_id=recipient.id, status="queued",
                idempotency_key=f"{campaign.id}:{recipient.id}",
            ))
        campaign.status = CampaignStatus.RUNNING
        campaign.approved_by = query.from_user.id
        campaign.approved_at = datetime.now(timezone.utc)
        await write_audit(session, actor=query.from_user.id, action="campaign.approved",
            target_type="campaign", target_id=str(campaign.id),
            details={"recipient_count": len(recipients)})
        await session.commit()
    try:
        send_campaign.delay(campaign_id)
    except Exception:
        async with SessionLocal() as session:
            campaign = await session.get(Campaign, campaign_id)
            if campaign:
                campaign.status = CampaignStatus.FAILED
                await session.commit()
        await query.answer("صف ارسال در دسترس نیست؛ کمپین متوقف شد.", show_alert=True)
        return
    await query.message.answer(f"🚀 کمپین #{campaign_id} تأیید شد و {len(recipients)} ایمیل در صف ارسال قرار گرفت.")
    await query.answer("کمپین تأیید شد.")


@router.callback_query(F.data == "campaign:list")
async def list_campaigns(query: CallbackQuery) -> None:
    if query.from_user.id != settings.owner_telegram_id:
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    async with SessionLocal() as session:
        rows = list((await session.scalars(select(Campaign).order_by(Campaign.id.desc()).limit(15))).all())
    if not rows:
        body = "هنوز کمپینی ثبت نشده است."
    else:
        body = "📨 <b>آخرین کمپین‌ها</b>\n\n" + "\n".join(
            f"#{row.id} · {row.name} · {row.status.value}" for row in rows)
    await query.message.edit_text(body, reply_markup=section_menu("campaigns"), parse_mode="HTML")
    await query.answer()


@router.message(F.text == "/cancel")
async def cancel_campaign(message: Message, state: FSMContext) -> None:
    if await state.get_state():
        await state.clear()
        await message.answer("ساخت کمپین لغو شد.")
