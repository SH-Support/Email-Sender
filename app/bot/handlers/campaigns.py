from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select

from app.bot.keyboards import section_menu
from app.core.config import settings
from app.database.models import Campaign, CampaignStatus, EmailAccount
from app.database.session import SessionLocal
from app.services.audit import write_audit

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
        accounts = list((await session.scalars(
            select(EmailAccount).where(EmailAccount.active.is_(True)).order_by(EmailAccount.id)
        )).all())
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
            EmailAccount.id == account_id, EmailAccount.active.is_(True)
        ))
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
    if message.from_user.id != settings.owner_telegram_id:
        return
    body = (message.text or "").strip()
    if not body or len(body) > 100000:
        await message.answer("متن کمپین خالی یا بیش از حد طولانی است.")
        return
    data = await state.get_data()
    async with SessionLocal() as session:
        campaign = Campaign(
            name=data["name"], account_id=data["account_id"],
            subject=data["subject"], text_body=body,
            status=CampaignStatus.DRAFT,
        )
        session.add(campaign)
        await session.flush()
        await write_audit(
            session, actor=message.from_user.id, action="campaign.draft_created",
            target_type="campaign", target_id=str(campaign.id),
        )
        campaign_id = campaign.id
        await session.commit()
    await state.clear()
    await message.answer(
        f"📝 پیش‌نویس کمپین #{campaign_id} ذخیره شد.\n"
        f"موضوع: {data['subject']}\n\n"
        "این کمپین هنوز برای ارسال تأیید نشده است و هیچ ایمیلی ارسال نشده.",
        reply_markup=section_menu("campaigns"),
    )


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
            f"#{row.id} · {row.name} · {row.status.value}" for row in rows
        )
    await query.message.edit_text(body, reply_markup=section_menu("campaigns"), parse_mode="HTML")
    await query.answer()


@router.message(F.text == "/cancel")
async def cancel_campaign(message: Message, state: FSMContext) -> None:
    if await state.get_state():
        await state.clear()
        await message.answer("ساخت کمپین لغو شد.")
