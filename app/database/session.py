from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import settings

# Celery tasks create and close an asyncio event loop per task via asyncio.run().
# A normal SQLAlchemy pool can retain asyncpg connections attached to a previous
# loop, causing "Future attached to a different loop" on the next task.
# NullPool ensures connections are not reused across separate event loops.
engine = create_async_engine(
    settings.database_url,
    poolclass=NullPool,
    pool_pre_ping=True,
)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)
