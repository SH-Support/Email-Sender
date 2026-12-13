from sqlalchemy import select
from app.core.config import settings
from app.database.models import Admin, AdminRole
from app.database.session import SessionLocal


async def is_admin(telegram_id: int) -> bool:
    if telegram_id == settings.owner_telegram_id:
        return True
    async with SessionLocal() as session:
        admin = await session.scalar(select(Admin).where(
            Admin.telegram_id == telegram_id, Admin.active.is_(True)))
        return admin is not None


async def has_permission(telegram_id: int, permission: str) -> bool:
    if telegram_id == settings.owner_telegram_id:
        return True
    async with SessionLocal() as session:
        admin = await session.scalar(select(Admin).where(
            Admin.telegram_id == telegram_id, Admin.active.is_(True)))
    if admin is None:
        return False
    return admin.role in {AdminRole.OWNER, AdminRole(permission)}
