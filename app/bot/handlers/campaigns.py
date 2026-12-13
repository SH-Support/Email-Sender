from datetime import datetime, timezone
from html import escape
from zoneinfo import ZoneInfo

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
from app.services.permissions import has_permission

router = Router()


class CampaignWizard(StatesGroup):
    name = State()
    subject = State()
    body = State()
    html_body = State()
    schedule = State()


@router.callback_query(F.data == "campaign:create")
async def start_campaign(query: CallbackQuery, state: FSMContext) -> None:
    if not await has_permission(query.from_user.id, "campaigns"):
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
    if not await has_permission(query.from_user.id, "campaigns"):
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
    if message.from_user is None or not await has_permission(message.from_user.id, "campaigns"):
        return
    body = (message.text or "").strip()
    if not body or len(body) > 100000:
        await message.answer("متن کمپین خالی یا بیش از حد طولانی است.")
        return
    await state.update_data(body=body)
    await state.set_state(CampaignWizard.html_body)
    await message.answer("اگر نسخه HTML ایمیل را دارید ارسال کنید؛ در غیر این صورت /skip را بفرستید.")


@router.message(CampaignWizard.html_body)
async def campaign_html_body(message: Message, state: FSMContext) -> None:
    if message.from_user is None or not await has_permission(message.from_user.id, "campaigns"):
        return
    raw_html = (message.text or "").strip()
    if raw_html.lower() == "/skip":
        html_body = None
    elif not raw_html or len(raw_html) > 100000:
        await message.answer("HTML خالی یا بیش از حد طولانی است؛ HTML معتبر بفرستید یا /skip را انتخاب کنید.")
        return
    else:
        html_body = raw_html
    await state.update_data(html_body=html_body)
    await state.set_state(CampaignWizard.schedule)
    await message.answer(
        "زمان ارسال را وارد کنید:\\n"
        "• برای ارسال پس از تأیید: now\\n"
        "• برای زمان‌بندی: YYYY-MM-DD HH:MM\\n"
        f"منطقه زمانی تنظیم‌شده: {settings.app_timezone}"
    )


@router.message(CampaignWizard.schedule)
async def campaign_schedule(message: Message, state: FSMContext) -> None:
    if message.from_user is None or not await has_permission(message.from_user.id, "campaigns"):
        return
    raw = (message.text or "").strip()
    if raw.lower() == "/cancel":
        await state.clear()
        await message.answer("ساخت کمپین لغو شد.")
        return
    scheduled_at = None
    if raw.lower() != "now":
        try:
            local_time = datetime.strptime(raw, "%Y-%m-%d %H:%M").replace(tzinfo=ZoneInfo(settings.app_timezone))
            scheduled_at = local_time.astimezone(timezone.utc)
            if scheduled_at <= datetime.now(timezone.utc):
                raise ValueError
        except (ValueError, KeyError):
            await message.answer("زمان نامعتبر است یا در گذشته قرار دارد. قالب صحیح: YYYY-MM-DD HH:MM")
            return
    data = await state.get_data()
    async with SessionLocal() as session:
        campaign = Campaign(name=data["name"], account_id=data["account_id"],
            subject=data["subject"], text_body=data["body"], html_body=data.get("html_body"), scheduled_at=scheduled_at,
            status=CampaignStatus.DRAFT)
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
    schedule_text = scheduled_at.astimezone(ZoneInfo(settings.app_timezone)).strftime("%Y-%m-%d %H:%M") if scheduled_at else "پس از تأیید"
    await message.answer(
        f"📝 پیش‌نویس کمپین #{campaign_id} ذخیره شد.\nموضوع: {escape(data['subject'])}\nزمان: {schedule_text}\n"
        "برای بررسی تعداد گیرندگان واجد شرایط و مشاهده پیش‌نمایش، دکمه زیر را بزنید. هنوز ایمیلی ارسال نشده.",
        reply_markup=kb.as_markup())


@router.callback_query(F.data.startswith("campaign:review:"))
async def review_campaign(query: CallbackQuery) -> None:
    if not await has_permission(query.from_user.id, "campaigns"):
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
            Recipient.consented.is_(True), Recipient.unsubscribed.is_(False), Recipient.consent_source.is_not(None)))
    preview = escape(campaign.text_body[:700])
    schedule = campaign.scheduled_at.astimezone(ZoneInfo(settings.app_timezone)).strftime("%Y-%m-%d %H:%M") if campaign.scheduled_at else "بلافاصله پس از تأیید"
    body = (
        f"🔍 <b>بررسی کمپین #{campaign.id}</b>\n\n"
        f"نام: {escape(campaign.name)}\nفرستنده: {escape(account.sender_email if account else 'ناموجود')}\n"
        f"موضوع: {escape(campaign.subject)}\nگیرندگان واجد شرایط: <b>{count or 0}</b>\n"
        f"زمان: {schedule}\nوضعیت: {campaign.status.value}\n\n"
        f"<pre>{preview}</pre>\n\n"
        "تأیید نهایی، ارسال واقعی به تمام گیرندگان دارای رضایت معتبر را در صف قرار می‌دهد."
    )
    kb = InlineKeyboardBuilder()
    if campaign.status == CampaignStatus.DRAFT:
        kb.button(text="✅ تأیید نهایی و زمان‌بندی ارسال", callback_data=f"campaign:approve:{campaign.id}")
    kb.button(text="🔙 بازگشت", callback_data="menu:campaigns")
    kb.adjust(1)
    await query.message.answer(body, reply_markup=kb.as_markup(), parse_mode="HTML")
    await query.answer()


@router.callback_query(F.data.startswith("campaign:approve:"))
async def approve_campaign(query: CallbackQuery) -> None:
    if not await has_permission(query.from_user.id, "campaigns"):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    if not settings.public_base_url:
        await query.answer("ابتدا PUBLIC_BASE_URL با HTTPS را تنظیم کنید.", show_alert=True)
        return
    campaign_id = int(query.data.rsplit(":", 1)[1])
    scheduled_for_later = False
    recipient_count = 0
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
        recipient_count = len(recipients)
        if not recipients:
            await query.answer("گیرنده واجد شرایطی وجود ندارد.", show_alert=True)
            return
        if recipient_count > settings.max_recipients_per_campaign:
            await query.answer(f"تعداد گیرندگان از سقف {settings.max_recipients_per_campaign} بیشتر است.", show_alert=True)
            return
        for recipient in recipients:
            session.add(Delivery(campaign_id=campaign.id, recipient_id=recipient.id,
                status="queued", idempotency_key=f"{campaign.id}:{recipient.id}"))
        campaign.approved_by = query.from_user.id
        campaign.approved_at = datetime.now(timezone.utc)
        scheduled_for_later = bool(campaign.scheduled_at and campaign.scheduled_at > datetime.now(timezone.utc))
        campaign.status = CampaignStatus.SCHEDULED if scheduled_for_later else CampaignStatus.RUNNING
        await write_audit(session, actor=query.from_user.id, action="campaign.approved",
            target_type="campaign", target_id=str(campaign.id),
            details={"recipient_count": recipient_count, "scheduled": scheduled_for_later})
        await session.commit()
    if not scheduled_for_later:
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
    await query.message.answer(
        f"✅ کمپین #{campaign_id} تأیید شد.\nگیرندگان: {recipient_count}\n"
        + ("⏰ برای زمان تعیین‌شده برنامه‌ریزی شد." if scheduled_for_later else "🚀 ارسال در صف قرار گرفت.")
    )
    await query.answer("کمپین تأیید شد.")


@router.callback_query(F.data == "campaign:list")
async def list_campaigns(query: CallbackQuery) -> None:
    if not await has_permission(query.from_user.id, "campaigns"):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    async with SessionLocal() as session:
        rows = list((await session.scalars(select(Campaign).order_by(Campaign.id.desc()).limit(12))).all())
    if not rows:
        await query.message.edit_text("هنوز کمپینی ثبت نشده است.", reply_markup=section_menu("campaigns"))
    else:
        body = "📨 <b>آخرین کمپین‌ها</b>\nبرای مدیریت هر کمپین، دکمه مربوط به آن را انتخاب کنید."
        kb = InlineKeyboardBuilder()
        for row in rows:
            kb.button(text=f"#{row.id} · {row.name[:24]} · {row.status.value}", callback_data=f"campaign:stats:{row.id}")
            if row.status == CampaignStatus.RUNNING:
                kb.button(text=f"⏸ توقف #{row.id}", callback_data=f"campaign:pause:{row.id}")
            elif row.status == CampaignStatus.PAUSED:
                kb.button(text=f"▶️ ادامه #{row.id}", callback_data=f"campaign:resume:{row.id}")
            if row.status in {CampaignStatus.DRAFT, CampaignStatus.SCHEDULED, CampaignStatus.RUNNING, CampaignStatus.PAUSED}:
                kb.button(text=f"✖️ لغو #{row.id}", callback_data=f"campaign:cancel:{row.id}")
        kb.button(text="🔙 بازگشت", callback_data="menu:home")
        kb.adjust(1)
        await query.message.edit_text(body, reply_markup=kb.as_markup(), parse_mode="HTML")
    await query.answer()


@router.callback_query(F.data.startswith("campaign:stats:"))
async def campaign_stats(query: CallbackQuery) -> None:
    if not await has_permission(query.from_user.id, "campaigns"):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    campaign_id = int(query.data.rsplit(":", 1)[1])
    async with SessionLocal() as session:
        campaign = await session.get(Campaign, campaign_id)
        if campaign is None:
            await query.answer("کمپین پیدا نشد", show_alert=True)
            return
        rows = (await session.execute(
            select(Delivery.status, func.count()).where(Delivery.campaign_id == campaign_id).group_by(Delivery.status)
        )).all()
    counts = {status: count for status, count in rows}
    body = (
        f"📊 <b>گزارش کمپین #{campaign.id}</b>\n"
        f"نام: {escape(campaign.name)}\nوضعیت: {campaign.status.value}\n\n"
        f"در صف: {counts.get('queued', 0)}\n"
        f"در حال ارسال: {counts.get('sending', 0)}\n"
        f"ارسال‌شده: {counts.get('sent', 0)}\n"
        f"ناموفق: {counts.get('failed', 0)}\n"
        f"ردشده: {counts.get('skipped', 0)}\n"
        f"نامشخص (وقفه worker): {counts.get('uncertain', 0)}"
    )
    kb = InlineKeyboardBuilder()
    if campaign.status == CampaignStatus.RUNNING:
        kb.button(text="⏸ توقف", callback_data=f"campaign:pause:{campaign_id}")
    elif campaign.status == CampaignStatus.PAUSED:
        kb.button(text="▶️ ادامه", callback_data=f"campaign:resume:{campaign_id}")
    if campaign.status in {CampaignStatus.DRAFT, CampaignStatus.SCHEDULED, CampaignStatus.RUNNING, CampaignStatus.PAUSED}:
        kb.button(text="✖️ لغو کمپین", callback_data=f"campaign:cancel:{campaign_id}")
    kb.button(text="🔙 بازگشت", callback_data="campaign:list")
    kb.adjust(1)
    await query.message.answer(body, reply_markup=kb.as_markup(), parse_mode="HTML")
    await query.answer()


@router.callback_query(F.data.startswith("campaign:pause:"))
async def pause_campaign(query: CallbackQuery) -> None:
    if not await has_permission(query.from_user.id, "campaigns"):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    campaign_id = int(query.data.rsplit(":", 1)[1])
    async with SessionLocal() as session:
        campaign = await session.get(Campaign, campaign_id)
        if campaign is None or campaign.status != CampaignStatus.RUNNING:
            await query.answer("این کمپین در حال اجرا نیست.", show_alert=True)
            return
        campaign.status = CampaignStatus.PAUSED
        await write_audit(session, actor=query.from_user.id, action="campaign.paused", target_type="campaign", target_id=str(campaign_id))
        await session.commit()
    await query.message.answer(f"⏸ کمپین #{campaign_id} متوقف شد. ارسال جاری ممکن است تکمیل شود.")
    await query.answer()


@router.callback_query(F.data.startswith("campaign:resume:"))
async def resume_campaign(query: CallbackQuery) -> None:
    if not await has_permission(query.from_user.id, "campaigns"):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    campaign_id = int(query.data.rsplit(":", 1)[1])
    async with SessionLocal() as session:
        campaign = await session.get(Campaign, campaign_id)
        if campaign is None or campaign.status != CampaignStatus.PAUSED:
            await query.answer("این کمپین متوقف‌شده نیست.", show_alert=True)
            return
        campaign.status = CampaignStatus.RUNNING
        await write_audit(session, actor=query.from_user.id, action="campaign.resumed", target_type="campaign", target_id=str(campaign_id))
        await session.commit()
    try:
        send_campaign.delay(campaign_id)
    except Exception:
        async with SessionLocal() as session:
            campaign = await session.get(Campaign, campaign_id)
            if campaign:
                campaign.status = CampaignStatus.PAUSED
                await session.commit()
        await query.answer("صف ارسال در دسترس نیست.", show_alert=True)
        return
    await query.message.answer(f"▶️ ارسال کمپین #{campaign_id} ادامه یافت.")
    await query.answer()


@router.callback_query(F.data.startswith("campaign:cancel:"))
async def cancel_campaign_action(query: CallbackQuery) -> None:
    if not await has_permission(query.from_user.id, "campaigns"):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    campaign_id = int(query.data.rsplit(":", 1)[1])
    async with SessionLocal() as session:
        campaign = await session.get(Campaign, campaign_id)
        if campaign is None or campaign.status in {CampaignStatus.COMPLETED, CampaignStatus.CANCELLED, CampaignStatus.FAILED}:
            await query.answer("این کمپین قابل لغو نیست.", show_alert=True)
            return
        campaign.status = CampaignStatus.CANCELLED
        await session.execute(
            __import__("sqlalchemy").update(Delivery).where(
                Delivery.campaign_id == campaign_id, Delivery.status == "queued"
            ).values(status="cancelled")
        )
        await write_audit(session, actor=query.from_user.id, action="campaign.cancelled", target_type="campaign", target_id=str(campaign_id))
        await session.commit()
    await query.message.answer(f"✖️ کمپین #{campaign_id} لغو شد.")
    await query.answer()


@router.message(F.text == "/cancel")
async def cancel_campaign_wizard(message: Message, state: FSMContext) -> None:
    if await state.get_state():
        await state.clear()
        await message.answer("ساخت کمپین لغو شد.")
