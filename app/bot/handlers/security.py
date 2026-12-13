from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message
from app.bot.styled_keyboard import InlineKeyboardBuilder
from sqlalchemy import select

from app.core.config import settings
from app.database.models import Admin, AdminRole
from app.database.session import SessionLocal
from app.services.audit import write_audit

router = Router()


class AddAdmin(StatesGroup):
    telegram_id = State()


def owner_only(user_id: int) -> bool:
    return user_id == settings.owner_telegram_id


@router.callback_query(F.data == "security:admins")
async def list_admins(query: CallbackQuery) -> None:
    if not owner_only(query.from_user.id):
        await query.answer("فقط مالک ربات به مدیریت مدیران دسترسی دارد.", show_alert=True)
        return
    async with SessionLocal() as session:
        admins = list((await session.scalars(select(Admin).order_by(Admin.id))).all())
    lines = [f"👑 مالک اصلی: {settings.owner_telegram_id}"]
    kb = InlineKeyboardBuilder()
    for admin in admins:
        lines.append(f"{'🟢' if admin.active else '⚪'} {admin.telegram_id} — {admin.role.value}")
        if admin.active and admin.telegram_id != settings.owner_telegram_id:
            kb.button(text=f"غیرفعال‌سازی {admin.telegram_id}", callback_data=f"security:disable:{admin.telegram_id}")
    kb.button(text="➕ افزودن مدیر", callback_data="security:add_admin")
    kb.button(text="🔙 بازگشت", callback_data="menu:settings")
    kb.adjust(1)
    await query.message.edit_text("🛡 <b>مدیران سامانه</b>\n\n" + "\n".join(lines), reply_markup=kb.as_markup(), parse_mode="HTML")
    await query.answer()


@router.callback_query(F.data == "security:add_admin")
async def begin_add_admin(query: CallbackQuery, state: FSMContext) -> None:
    if not owner_only(query.from_user.id):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    await state.set_state(AddAdmin.telegram_id)
    await query.message.answer("شناسه عددی تلگرام مدیر جدید را ارسال کنید:")
    await query.answer()


@router.message(AddAdmin.telegram_id)
async def receive_admin_id(message: Message, state: FSMContext) -> None:
    if message.from_user is None or not owner_only(message.from_user.id):
        return
    try:
        telegram_id = int((message.text or "").strip())
        if telegram_id <= 0 or telegram_id == settings.owner_telegram_id:
            raise ValueError
    except ValueError:
        await message.answer("شناسه تلگرام معتبر نیست.")
        return
    await state.update_data(telegram_id=telegram_id)
    kb = InlineKeyboardBuilder()
    kb.button(text="مدیر کمپین‌ها", callback_data="security:role:campaigns")
    kb.button(text="مدیر گیرندگان", callback_data="security:role:recipients")
    kb.button(text="فقط گزارش‌ها", callback_data="security:role:reports")
    kb.button(text="🔙 لغو", callback_data="security:cancel")
    kb.adjust(1)
    await message.answer("سطح دسترسی را انتخاب کنید:", reply_markup=kb.as_markup())


@router.callback_query(F.data.startswith("security:role:"))
async def assign_admin_role(query: CallbackQuery, state: FSMContext) -> None:
    if not owner_only(query.from_user.id):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    role_value = query.data.rsplit(":", 1)[1]
    if role_value not in {"campaigns", "recipients", "reports"}:
        await query.answer("نقش نامعتبر است", show_alert=True)
        return
    data = await state.get_data()
    telegram_id = data.get("telegram_id")
    if not telegram_id:
        await query.answer("فرایند افزودن مدیر منقضی شده است.", show_alert=True)
        return
    async with SessionLocal() as session:
        admin = await session.scalar(select(Admin).where(Admin.telegram_id == telegram_id))
        if admin is None:
            admin = Admin(telegram_id=telegram_id, role=AdminRole(role_value), active=True)
            session.add(admin)
        else:
            admin.role = AdminRole(role_value)
            admin.active = True
        await write_audit(session, actor=query.from_user.id, action="admin.role_assigned",
            target_type="admin", target_id=str(telegram_id), details={"role": role_value})
        await session.commit()
    await state.clear()
    await query.message.answer(f"✅ مدیر {telegram_id} با نقش {role_value} ثبت شد.")
    await query.answer()


@router.callback_query(F.data.startswith("security:disable:"))
async def disable_admin(query: CallbackQuery) -> None:
    if not owner_only(query.from_user.id):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    telegram_id = int(query.data.rsplit(":", 1)[1])
    async with SessionLocal() as session:
        admin = await session.scalar(select(Admin).where(Admin.telegram_id == telegram_id))
        if admin is None or telegram_id == settings.owner_telegram_id:
            await query.answer("مدیر پیدا نشد یا قابل غیرفعال‌سازی نیست.", show_alert=True)
            return
        admin.active = False
        await write_audit(session, actor=query.from_user.id, action="admin.disabled",
            target_type="admin", target_id=str(telegram_id))
        await session.commit()
    await query.message.answer(f"مدیر {telegram_id} غیرفعال شد.")
    await query.answer()


@router.callback_query(F.data == "security:cancel")
async def cancel_add_admin(query: CallbackQuery, state: FSMContext) -> None:
    if not owner_only(query.from_user.id):
        await query.answer("دسترسی مجاز نیست", show_alert=True)
        return
    await state.clear()
    await query.message.answer("افزودن مدیر لغو شد.")
    await query.answer()


@router.message(F.text == "/cancel")
async def cancel_admin(message: Message, state: FSMContext) -> None:
    if await state.get_state():
        await state.clear()
        await message.answer("عملیات لغو شد.")
