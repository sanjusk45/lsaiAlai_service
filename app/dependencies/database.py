from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession

from ..core.database import SessionLocal


async def get_db() -> AsyncIterator[AsyncSession]:
    """One database session per request."""
    async with SessionLocal() as session:
        yield session
