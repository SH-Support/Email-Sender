import json
from sqlalchemy.ext.asyncio import AsyncSession
from app.database.models import AuditLog


async def write_audit(
    session: AsyncSession, *, actor: int, action: str,
    target_type: str | None = None, target_id: str | None = None,
    details: dict | None = None,
) -> None:
    session.add(AuditLog(
        actor_telegram_id=actor,
        action=action,
        target_type=target_type,
        target_id=target_id,
        details=json.dumps(details, ensure_ascii=False) if details else None,
    ))
