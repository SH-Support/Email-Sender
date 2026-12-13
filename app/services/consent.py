from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.database.models import Recipient


async def eligible_recipients(session: AsyncSession, recipient_ids: list[int] | None = None):
    statement = select(Recipient).where(
        Recipient.consented.is_(True),
        Recipient.unsubscribed.is_(False),
        Recipient.consent_source.is_not(None),
    )
    if recipient_ids is not None:
        statement = statement.where(Recipient.id.in_(recipient_ids))
    return list((await session.scalars(statement)).all())


def record_consent(recipient: Recipient, *, source: str) -> None:
    if not source.strip():
        raise ValueError("A consent source is required")
    recipient.consented = True
    recipient.unsubscribed = False
    recipient.consent_source = source.strip()[:200]
    recipient.consented_at = datetime.now(timezone.utc)


async def unsubscribe(session: AsyncSession, token: str) -> bool:
    recipient = await session.scalar(select(Recipient).where(Recipient.unsubscribe_token == token))
    if recipient is None:
        return False
    recipient.unsubscribed = True
    await session.commit()
    return True
