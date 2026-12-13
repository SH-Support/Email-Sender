from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo
from html import escape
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
    subject = State()
    body = State()
    duration = State()
    count = State()

async def _account_keyboard(state: FSMContext, accounts: list[EmailAccount]):
    data = await state.get_data()
    selected = set(data.get("selected_account_ids", []))
    kb = InlineKeyboardBuilder()
    for account in accounts:
        mark = "✅" if account.id in selected else "▫️"
        kb.button(text=f"{mark} {account.label} · {account.sender_email}", callback_data=f"campaign:toggle:{account.id}")
    kb.button(text="ادامه ➡️", callback_data="campaign:accounts_done")
    kb.button(text="🔙 بازگشت", callback_data="menu:campaigns")
    kb.adjust(1)
    return kb.as_markup()

@router.callback_query(F.data == "campaign:create")
async def start_campaign(query: CallbackQuery, state: FSMContext) -> None:
    if not await has_permission(query.from_user.id, "campaigns"):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    async with SessionLocal() as session:
        accounts = list((await session.scalars(select(EmailAccount).where(
            EmailAccount.active.is_(True)).order_by(EmailAccount.id))).all())
    if not accounts:
        await query.message.answer("ابتدا حداقل یک حساب ایمیل فعال متصل کنید.")
        await query.answer()
        return
    await state.clear()
    await state.update_data(selected_account_ids=[])
    await query.message.answer("مرحله ۱ از ۵ — یک یا چند حساب فرستنده را انتخاب کن؛ برای انتخاب چند حساب، چند دکمه را بزن:",
        reply_markup=await _account_keyboard(state, accounts))
    await query.answer()

@router.callback_query(F.data.startswith("campaign:toggle:"))
async def toggle_campaign_account(query: CallbackQuery, state: FSMContext) -> None:
    if not await has_permission(query.from_user.id, "campaigns"):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    try:
        account_id = int(query.data.rsplit(":", 1)[1])
    except ValueError:
        await query.answer("حساب نامعتبر است", show_alert=True)
        return
    async with SessionLocal() as session:
        account = await session.scalar(select(EmailAccount).where(EmailAccount.id == account_id, EmailAccount.active.is_(True)))
        accounts = list((await session.scalars(select(EmailAccount).where(EmailAccount.active.is_(True)).order_by(EmailAccount.id))).all())
    if account is None:
        await query.answer("این حساب فعال نیست.", show_alert=True)
        return
    data = await state.get_data()
    selected = set(data.get("selected_account_ids", []))
    if account_id in selected:
        selected.remove(account_id)
    else:
        selected.add(account_id)
    await state.update_data(selected_account_ids=sorted(selected))
    await query.message.edit_reply_markup(reply_markup=await _account_keyboard(state, accounts))
    await query.answer("انتخاب به‌روزرسانی شد.")

@router.callback_query(F.data == "campaign:accounts_done")
async def campaign_accounts_done(query: CallbackQuery, state: FSMContext) -> None:
    data = await state.get_data()
    ids = data.get("selected_account_ids", [])
    if not ids:
        await query.answer("حداقل یک حساب انتخاب کن.", show_alert=True)
        return
    await state.set_state(CampaignWizard.subject)
    await query.message.answer("مرحله ۲ از ۵ — موضوع ایمیل (Subject) را وارد کن:")
    await query.answer()

@router.message(CampaignWizard.subject)
async def campaign_subject(message: Message, state: FSMContext) -> None:
    subject = (message.text or "").strip()
    if not subject or len(subject) > 998:
        await message.answer("موضوع خالی یا بیش از حد طولانی است؛ دوباره بفرست.")
        return
    await state.update_data(subject=subject)
    await state.set_state(CampaignWizard.body)
    await message.answer("مرحله ۳ از ۵ — متن ایمیل را بفرست. برای لغو /cancel را بفرست.")

@router.message(CampaignWizard.body)
async def campaign_body(message: Message, state: FSMContext) -> None:
    if message.from_user is None or not await has_permission(message.from_user.id, "campaigns"):
        return
    body = (message.text or "").strip()
    if not body or len(body) > 100000:
        await message.answer("متن خالی یا بیش از حد طولانی است؛ دوباره بفرست.")
        return
    await state.update_data(body=body)
    await state.set_state(CampaignWizard.duration)
    await message.answer("مرحله ۴ از ۵ — مدت زمان پخش ارسال را به دقیقه وارد کن. برای ارسال در اولین فرصت عدد ۰ را بفرست.")

@router.message(CampaignWizard.duration)
async def campaign_duration(message: Message, state: FSMContext) -> None:
    try:
        minutes = int((message.text or "").strip())
        if minutes < 0 or minutes > 10080:
            raise ValueError
    except ValueError:
        await message.answer("مدت زمان باید عددی بین ۰ تا ۱۰۰۸۰ دقیقه باشد.")
        return
    await state.update_data(duration_seconds=minutes * 60)
    await state.set_state(CampaignWizard.count)
    await message.answer("مرحله ۵ از ۵ — تعداد کل ایمیل‌هایی که می‌خواهی ارسال شوند را وارد کن:")

@router.message(CampaignWizard.count)
async def campaign_count(message: Message, state: FSMContext) -> None:
    if message.from_user is None or not await has_permission(message.from_user.id, "campaigns"):
        return
    try:
        count = int((message.text or "").strip())
        if count < 1 or count > settings.max_recipients_per_campaign:
            raise ValueError
    except ValueError:
        await message.answer(f"تعداد باید بین ۱ تا {settings.max_recipients_per_campaign} باشد.")
        return
    data = await state.get_data()
    account_ids = data["selected_account_ids"]
    async with SessionLocal() as session:
        active = list((await session.scalars(select(EmailAccount).where(
            EmailAccount.id.in_(account_ids), EmailAccount.active.is_(True)))).all())
        if len(active) != len(account_ids):
            await message.answer("یکی از حساب‌های انتخاب‌شده غیرفعال شده؛ ساخت کمپین را از ابتدا شروع کن.")
            await state.clear()
            return
        campaign = Campaign(name=f"Campaign {datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}",
            account_id=account_ids[0], selected_account_ids=account_ids, target_count=count,
            duration_seconds=data["duration_seconds"], subject=data["subject"], text_body=data["body"],
            html_body=None, scheduled_at=None, status=CampaignStatus.DRAFT)
        session.add(campaign)
        await session.flush()
        await write_audit(session, actor=message.from_user.id, action="campaign.draft_created",
            target_type="campaign", target_id=str(campaign.id),
            details={"sender_accounts": account_ids, "target_count": count, "duration_seconds": data["duration_seconds"]})
        campaign_id = campaign.id
        await session.commit()
    await state.clear()
    kb = InlineKeyboardBuilder()
    kb.button(text="🔍 بررسی و پیش‌نمایش", callback_data=f"campaign:review:{campaign_id}")
    kb.button(text="🔙 بازگشت", callback_data="menu:campaigns")
    kb.adjust(1)
    await message.answer(f"📝 پیش‌نویس کمپین #{campaign_id} ساخته شد. هنوز ایمیلی ارسال نشده.", reply_markup=kb.as_markup())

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
        account_ids = campaign.selected_account_ids or [campaign.account_id]
        accounts = list((await session.scalars(select(EmailAccount).where(EmailAccount.id.in_(account_ids)))).all())
        count = await session.scalar(select(func.count()).select_from(Recipient).where(
            Recipient.consented.is_(True), Recipient.unsubscribed.is_(False), Recipient.consent_source.is_not(None)))
        count = min(count or 0, campaign.target_count or (count or 0))
    preview = escape(campaign.text_body[:700])
    schedule = campaign.scheduled_at.astimezone(ZoneInfo(settings.app_timezone)).strftime("%Y-%m-%d %H:%M") if campaign.scheduled_at else "بلافاصله پس از تأیید"
    body = (
        f"🔍 <b>بررسی کمپین #{campaign.id}</b>\n\n"
        f"نام: {escape(campaign.name)}\nفرستنده‌ها: {escape(', '.join(a.sender_email for a in accounts))}\n"
        f"موضوع: {escape(campaign.subject)}\nتعداد هدف: <b>{campaign.target_count or 0}</b> | واجد شرایط: <b>{count or 0}</b>\n"
        f"مدت پخش: {campaign.duration_seconds // 60} دقیقه\nزمان: {schedule}\nوضعیت: {campaign.status.value}\n\n"
        f"<pre>{preview}</pre>\n\n"
        "تأیید نهایی، تعداد تعیین‌شده را فقط برای گیرندگان دارای رضایت معتبر و لغو‌اشتراک‌نکرده در صف قرار می‌دهد."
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
        account_ids = campaign.selected_account_ids or [campaign.account_id]
        accounts = list((await session.scalars(select(EmailAccount).where(
            EmailAccount.id.in_(account_ids), EmailAccount.active.is_(True)).order_by(EmailAccount.id))).all())
        if len(accounts) != len(account_ids):
            await query.answer("یکی از حساب‌های فرستنده فعال نیست.", show_alert=True)
            return
        recipients = list((await session.scalars(select(Recipient).where(
            Recipient.consented.is_(True), Recipient.unsubscribed.is_(False),
            Recipient.consent_source.is_not(None)).order_by(Recipient.id).limit(campaign.target_count or settings.max_recipients_per_campaign))).all())
        recipient_count = len(recipients)
        if not recipients:
            await query.answer("گیرنده واجد شرایطی وجود ندارد.", show_alert=True)
            return
        if recipient_count > settings.max_recipients_per_campaign:
            await query.answer(f"تعداد گیرندگان از سقف {settings.max_recipients_per_campaign} بیشتر است.", show_alert=True)
            return
        start_at = datetime.now(timezone.utc)
        span = campaign.duration_seconds or 0
        for index, recipient in enumerate(recipients):
            due_at = start_at + timedelta(seconds=(span * index / max(recipient_count - 1, 1)))
            sender_id = account_ids[index % len(account_ids)]
            session.add(Delivery(campaign_id=campaign.id, recipient_id=recipient.id,
                sender_account_id=sender_id, scheduled_for=due_at,
                status="queued", idempotency_key=f"{campaign.id}:{recipient.id}"))
        campaign.approved_by = query.from_user.id
        campaign.approved_at = datetime.now(timezone.utc)
        scheduled_for_later = False
        campaign.status = CampaignStatus.RUNNING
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
        + (f"⏱️ ارسال طی {campaign.duration_seconds // 60} دقیقه پخش می‌شود." if campaign.duration_seconds else "🚀 ارسال در صف قرار گرفت.")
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
