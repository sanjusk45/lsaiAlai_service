"""Queries on the refresh_tokens table."""

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import RefreshToken
from ..utils.time import as_utc, utcnow


async def get_by_hash(db: AsyncSession, token_hash: str) -> RefreshToken | None:
    return (await db.execute(select(RefreshToken).where(RefreshToken.token_hash == token_hash))).scalar_one_or_none()


async def list_active(db: AsyncSession, user_id: str) -> list[RefreshToken]:
    """Unrevoked, unexpired tokens = the user's signed-in devices."""
    rows = (
        await db.execute(
            select(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
            .order_by(RefreshToken.created_at.desc())
        )
    ).scalars()
    now = utcnow()
    return [t for t in rows if as_utc(t.expires_at) > now]


async def revoke_family(db: AsyncSession, family_id: str) -> None:
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


async def revoke_all_for_user(db: AsyncSession, user_id: str) -> None:
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
