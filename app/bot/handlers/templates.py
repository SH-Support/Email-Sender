from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select
from html import escape

from app.bot.styled_keyboard import InlineKeyboardBuilder
from app.database.models import EmailTemplate
from app.database.session import SessionLocal
from app.services.audit import write_audit
from app.services.permissions import has_permission

router = Router()


class TemplateWizard(StatesGroup):
    name = State()
    subject = State()
    body = State()
    visibility = State()
    edit_subject = State()
    edit_body = State()


BUILTIN_TEMPLATES = [
    ("تأیید ثبت‌نام", "تأیید ثبت‌نام شما", "سلام،\n\nثبت‌نام شما با موفقیت انجام شد. از همراهی شما سپاسگزاریم.\n\nبا احترام"),
    ("تأیید دریافت درخواست", "درخواست شما دریافت شد", "سلام،\n\nدرخواست شما با موفقیت دریافت شد و در حال بررسی است. در صورت نیاز به اطلاعات بیشتر با شما تماس می‌گیریم.\n\nبا احترام"),
    ("ارسال فاکتور", "فاکتور و جزئیات پرداخت", "سلام،\n\nفاکتور مربوط به درخواست شما آماده شده است. لطفاً جزئیات را بررسی کنید و در صورت وجود هرگونه پرسش با ما تماس بگیرید.\n\nبا احترام"),
    ("پیگیری پشتیبانی", "پیگیری درخواست پشتیبانی", "سلام،\n\nبرای پیگیری درخواست پشتیبانی شما پیام می‌دهیم. اگر مشکل همچنان وجود دارد، لطفاً پاسخ دهید و جزئیات بیشتری ارسال کنید.\n\nبا احترام"),
]


def _menu_keyboard():
    kb = InlineKeyboardBuilder()
    kb.button(text="📚 قالب‌های آماده و عمومی", callback_data="template:ready")
    kb.button(text="➕ ساخت قالب شخصی", callback_data="template:add")
    kb.button(text="🗃 قالب‌های من", callback_data="template:mine")
    kb.button(text="🌐 قالب‌های منتشرشده", callback_data="template:public")
    kb.button(text="🔙 بازگشت", callback_data="menu:home")
    kb.adjust(2, 2, 1)
    return kb.as_markup()


async def _seed_builtins(session) -> None:
    exists = await session.scalar(select(EmailTemplate.id).where(EmailTemplate.is_system.is_(True)).limit(1))
    if exists:
        return
    for name, subject, body in BUILTIN_TEMPLATES:
        session.add(EmailTemplate(name=name, subject=subject, text_body=body,
            owner_telegram_id=None, is_public=True, is_system=True))


async def _can_view(template: EmailTemplate, user_id: int) -> bool:
    return bool(template.is_system or template.is_public or template.owner_telegram_id == user_id)


async def _show_list(query: CallbackQuery, user_id: int, mode: str) -> None:
    async with SessionLocal() as session:
        if mode == "mine":
            rows = list((await session.scalars(select(EmailTemplate).where(
                EmailTemplate.owner_telegram_id == user_id).order_by(EmailTemplate.id.desc()).limit(30))).all())
            heading = "🗃 قالب‌های شخصی شما"
        else:
            await _seed_builtins(session)
            await session.commit()
            rows = list((await session.scalars(select(EmailTemplate).where(
                (EmailTemplate.is_system.is_(True)) | (EmailTemplate.is_public.is_(True))
            ).order_by(EmailTemplate.is_system.desc(), EmailTemplate.id.desc()).limit(40))).all())
            heading = "📚 قالب‌های آماده و منتشرشده" if mode == "ready" else "🌐 قالب‌های عمومی کاربران"
            if mode == "public":
                rows = [r for r in rows if r.is_public and not r.is_system]
    kb = InlineKeyboardBuilder()
    for row in rows:
        marker = "🌐" if row.is_public else "🔒"
        if row.is_system:
            marker = "⭐"
        kb.button(text=f"{marker} {row.name[:45]}", callback_data=f"template:view:{row.id}")
    kb.button(text="➕ ساخت قالب شخصی", callback_data="template:add")
    kb.button(text="🔙 بازگشت به قالب‌ها", callback_data="menu:templates")
    kb.adjust(2, 2, 1)
    body = heading + ("\n\nبرای مشاهده و استفاده، قالب را انتخاب کنید." if rows else "\n\nهنوز قالبی در این بخش وجود ندارد.")
    await query.message.edit_text(body, reply_markup=kb.as_markup())
    await query.answer()


@router.callback_query(F.data.in_({"template:ready", "template:list"}))
async def ready_templates(query: CallbackQuery) -> None:
    if not await has_permission(query.from_user.id, "campaigns"):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    await _show_list(query, query.from_user.id, "ready")


@router.callback_query(F.data == "template:public")
async def public_templates(query: CallbackQuery) -> None:
    if not await has_permission(query.from_user.id, "campaigns"):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    await _show_list(query, query.from_user.id, "public")


@router.callback_query(F.data == "template:mine")
async def my_templates(query: CallbackQuery) -> None:
    if not await has_permission(query.from_user.id, "campaigns"):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    await _show_list(query, query.from_user.id, "mine")


@router.callback_query(F.data.startswith("template:view:"))
async def view_template(query: CallbackQuery) -> None:
    if not await has_permission(query.from_user.id, "campaigns"):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    try:
        template_id = int(query.data.rsplit(":", 1)[1])
    except ValueError:
        await query.answer("قالب نامعتبر است.", show_alert=True)
        return
    async with SessionLocal() as session:
        row = await session.get(EmailTemplate, template_id)
        if row is None or not await _can_view(row, query.from_user.id):
            await query.answer("قالب پیدا نشد یا اجازه مشاهده آن را ندارید.", show_alert=True)
            return
        name, subject, body = row.name, row.subject, row.text_body
        owned = row.owner_telegram_id == query.from_user.id and not row.is_system
        visibility = row.is_public
    kb = InlineKeyboardBuilder()
    kb.button(text="📨 استفاده و ساخت ایمیل", callback_data=f"campaign:template:{template_id}")
    if owned:
        kb.button(text="✏️ ویرایش قالب", callback_data=f"template:edit:{template_id}")
        kb.button(text=("🔒 خصوصی‌کردن" if visibility else "🌐 انتشار عمومی"),
                  callback_data=f"template:visibility:{template_id}")
        kb.button(text="🗑 حذف قالب", callback_data=f"template:delete:{template_id}")
    kb.button(text="🔙 بازگشت", callback_data="template:mine" if owned else "template:ready")
    kb.adjust(2, 2, 1)
    text = (f"🗂 <b>{escape(name)}</b>\n\n"
            f"<b>موضوع:</b> {escape(subject)}\n\n"
            f"<b>متن:</b>\n{escape(body[:2500])}\n\n"
            f"<b>دسترسی:</b> {'عمومی' if visibility else 'خصوصی'}")
    await query.message.edit_text(text, reply_markup=kb.as_markup(), parse_mode="HTML")
    await query.answer()


@router.callback_query(F.data == "template:add")
async def start_template(query: CallbackQuery, state: FSMContext) -> None:
    if not await has_permission(query.from_user.id, "campaigns"):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    await state.clear()
    await state.set_state(TemplateWizard.name)
    kb = InlineKeyboardBuilder()
    kb.button(text="🔙 بازگشت", callback_data="menu:templates")
    kb.button(text="🏠 منوی اصلی", callback_data="menu:home")
    kb.adjust(2)
    await query.message.answer("نام قالب را وارد کنید:", reply_markup=kb.as_markup())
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
    await message.answer("متن ایمیل را وارد کنید:")


@router.message(TemplateWizard.body)
async def template_body(message: Message, state: FSMContext) -> None:
    if message.from_user is None or not await has_permission(message.from_user.id, "campaigns"):
        return
    body = (message.text or "").strip()
    if not body or len(body) > 100000:
        await message.answer("متن قالب خالی یا بیش از حد طولانی است.")
        return
    await state.update_data(body=body)
    await state.set_state(TemplateWizard.visibility)
    kb = InlineKeyboardBuilder()
    kb.button(text="🔒 فقط خودم", callback_data="template:save:private")
    kb.button(text="🌐 انتشار برای همه", callback_data="template:save:public")
    kb.button(text="🔙 بازگشت", callback_data="template:back_body")
    kb.adjust(2, 1)
    await message.answer("قالب را چگونه ذخیره کنم؟", reply_markup=kb.as_markup())


@router.callback_query(F.data == "template:back_body")
async def back_to_template_body(query: CallbackQuery, state: FSMContext):
    await state.set_state(TemplateWizard.body)
    await query.message.answer("متن ایمیل را دوباره ارسال کنید:")
    await query.answer()


@router.callback_query(F.data.in_({"template:save:private", "template:save:public"}))
async def save_template(query: CallbackQuery, state: FSMContext):
    if not await has_permission(query.from_user.id, "campaigns"):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    data = await state.get_data()
    if not data.get("name") or not data.get("subject") or not data.get("body"):
        await query.answer("اطلاعات قالب ناقص است؛ دوباره شروع کنید.", show_alert=True)
        return
    is_public = query.data.endswith(":public")
    async with SessionLocal() as session:
        duplicate = await session.scalar(select(EmailTemplate.id).where(
            EmailTemplate.owner_telegram_id == query.from_user.id,
            EmailTemplate.name == data["name"]).limit(1))
        if duplicate:
            await query.answer("شما قبلاً قالبی با این نام ساخته‌اید.", show_alert=True)
            return
        row = EmailTemplate(name=data["name"], subject=data["subject"], text_body=data["body"],
            owner_telegram_id=query.from_user.id, is_public=is_public, is_system=False)
        session.add(row)
        await session.flush()
        await write_audit(session, actor=query.from_user.id, action="template.created",
            target_type="template", target_id=str(row.id),
            details={"visibility": "public" if is_public else "private"})
        await session.commit()
    await state.clear()
    await query.message.answer("✅ قالب ذخیره شد؛ " + ("همه کاربران مجاز می‌توانند آن را ببینند." if is_public else "فقط خودتان به آن دسترسی دارید."),
        reply_markup=_menu_keyboard())
    await query.answer()


@router.callback_query(F.data.startswith("template:visibility:"))
async def toggle_visibility(query: CallbackQuery):
    template_id = int(query.data.rsplit(":", 1)[1])
    async with SessionLocal() as session:
        row = await session.get(EmailTemplate, template_id)
        if row is None or row.owner_telegram_id != query.from_user.id or row.is_system:
            await query.answer("اجازه تغییر این قالب را ندارید.", show_alert=True)
            return
        row.is_public = not row.is_public
        await session.commit()
    await query.message.edit_text("✅ وضعیت انتشار قالب تغییر کرد. برای مشاهده نسخه به‌روز، از فهرست قالب‌ها آن را دوباره باز کنید.", reply_markup=_menu_keyboard())
    await query.answer("وضعیت انتشار تغییر کرد.")


@router.callback_query(F.data.startswith("template:delete:"))
async def delete_template(query: CallbackQuery):
    template_id = int(query.data.rsplit(":", 1)[1])
    async with SessionLocal() as session:
        row = await session.get(EmailTemplate, template_id)
        if row is None or row.owner_telegram_id != query.from_user.id or row.is_system:
            await query.answer("اجازه حذف این قالب را ندارید.", show_alert=True)
            return
        await session.delete(row)
        await session.commit()
    await query.answer("قالب حذف شد.")
    await query.message.edit_text("🗑 قالب حذف شد.", reply_markup=_menu_keyboard())


@router.callback_query(F.data.startswith("template:edit:"))
async def edit_template(query: CallbackQuery, state: FSMContext):
    template_id = int(query.data.rsplit(":", 1)[1])
    async with SessionLocal() as session:
        row = await session.get(EmailTemplate, template_id)
        if row is None or row.owner_telegram_id != query.from_user.id or row.is_system:
            await query.answer("اجازه ویرایش این قالب را ندارید.", show_alert=True)
            return
        await state.clear()
        await state.update_data(edit_template_id=template_id)
        await state.set_state(TemplateWizard.edit_subject)
        await query.message.answer(f"موضوع جدید برای «{row.name}» را وارد کنید:")
    await query.answer()


@router.message(TemplateWizard.edit_subject)
async def edit_template_subject(message: Message, state: FSMContext):
    subject = (message.text or "").strip()
    if not subject or len(subject) > 998:
        await message.answer("موضوع نامعتبر است.")
        return
    await state.update_data(edit_subject=subject)
    await state.set_state(TemplateWizard.edit_body)
    await message.answer("متن جدید قالب را وارد کنید:")


@router.message(TemplateWizard.edit_body)
async def edit_template_body(message: Message, state: FSMContext):
    body = (message.text or "").strip()
    if not body or len(body) > 100000:
        await message.answer("متن قالب نامعتبر است.")
        return
    data = await state.get_data()
    async with SessionLocal() as session:
        row = await session.get(EmailTemplate, data.get("edit_template_id"))
        if row is None or row.owner_telegram_id != message.from_user.id or row.is_system:
            await message.answer("قالب برای ویرایش در دسترس نیست.")
            await state.clear()
            return
        row.subject = data["edit_subject"]
        row.text_body = body
        await session.commit()
    await state.clear()
    await message.answer("✅ قالب ویرایش شد.", reply_markup=_menu_keyboard())


@router.message(F.text == "/cancel")
async def cancel_template(message: Message, state: FSMContext) -> None:
    if await state.get_state():
        await state.clear()
        await message.answer("عملیات لغو شد.", reply_markup=_menu_keyboard())
