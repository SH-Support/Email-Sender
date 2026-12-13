from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from app.bot.keyboards import section_menu
from app.core.config import settings
from app.database.models import EmailTemplate
from app.database.session import SessionLocal
from app.services.audit import write_audit
from app.services.permissions import has_permission

router = Router()


class TemplateWizard(StatesGroup):
    name = State()
    subject = State()
    body = State()


@router.callback_query(F.data == "template:add")
async def start_template(query: CallbackQuery, state: FSMContext) -> None:
    if not await has_permission(query.from_user.id, "campaigns"):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    await state.clear()
    await state.set_state(TemplateWizard.name)
    await query.message.answer("نام قالب را وارد کنید:")
    await query.answer()


@router.message(TemplateWizard.name)
async def template_name(message: Message, state: FSMContext) -> None:
    name = (message.text or "").strip()
    if not 2 <= len(name) <= 120:
        await message.answer("نام قالب باید بین ۲ تا ۱۲۰ نویسه باشد.")
        return
    await state.update_data(name=name)
    await state.set_state(TemplateWizard.subject)
    await message.answer("موضوع پیش‌فرض قالب را وارد کنید:")


@router.message(TemplateWizard.subject)
async def template_subject(message: Message, state: FSMContext) -> None:
    subject = (message.text or "").strip()
    if not subject or len(subject) > 998:
        await message.answer("موضوع خالی یا بیش از حد طولانی است.")
        return
    await state.update_data(subject=subject)
    await state.set_state(TemplateWizard.body)
    await message.answer("متن قالب را ارسال کنید:")


@router.message(TemplateWizard.body)
async def template_body(message: Message, state: FSMContext) -> None:
    if message.from_user is None or not await has_permission(message.from_user.id, "campaigns"):
        return
    body = (message.text or "").strip()
    if not body or len(body) > 100000:
        await message.answer("متن قالب خالی یا بیش از حد طولانی است.")
        return
    data = await state.get_data()
    async with SessionLocal() as session:
        exists = await session.scalar(select(EmailTemplate).where(EmailTemplate.name == data["name"]))
        if exists:
            await message.answer("قالبی با این نام وجود دارد؛ نام دیگری انتخاب کنید.")
            return
        template = EmailTemplate(name=data["name"], subject=data["subject"], text_body=body)
        session.add(template)
        await session.flush()
        await write_audit(session, actor=message.from_user.id, action="template.created",
            target_type="template", target_id=str(template.id))
        await session.commit()
    await state.clear()
    await message.answer("✅ قالب ذخیره شد.", reply_markup=section_menu("templates"))


@router.callback_query(F.data == "template:list")
async def list_templates(query: CallbackQuery) -> None:
    if not await has_permission(query.from_user.id, "campaigns"):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    async with SessionLocal() as session:
        rows = list((await session.scalars(select(EmailTemplate).order_by(EmailTemplate.id.desc()).limit(20))).all())
    body = "🗂 <b>قالب‌ها</b>\n\n" + ("\n".join(f"#{row.id} · {row.name} — {row.subject}" for row in rows) if rows else "هنوز قالبی ثبت نشده است.")
    await query.message.edit_text(body, reply_markup=section_menu("templates"), parse_mode="HTML")
    await query.answer()


@router.message(F.text == "/cancel")
async def cancel_template(message: Message, state: FSMContext) -> None:
    if await state.get_state():
        await state.clear()
        await message.answer("عملیات لغو شد.")
