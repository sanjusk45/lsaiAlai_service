"""Issuing, rotating and revoking access + refresh tokens."""

from datetime import timedelta

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import get_settings
from ..core.security import blocked_reason, create_access_token, hash_token, new_refresh_token
from ..exceptions import ForbiddenError, UnauthorizedError
from ..models import RefreshToken, User
from ..repositories import token_repository
from ..schemas import TokenOut
from .accounts import me_out
from ..utils.ids import new_id
from ..utils.time import as_utc, utcnow

settings = get_settings()


def _client(request: Request | None) -> tuple[str, str]:
    if request is None:
        return "", ""
    agent = (request.headers.get("user-agent") or "")[:300]
    ip = request.client.host if request.client else ""
    return agent, ip[:64]


async def issue_tokens(db: AsyncSession, user: User, request: Request | None = None, family_id: str | None = None) -> tuple[TokenOut, RefreshToken]:
    """New access token + refresh token. Caller commits."""
    raw = new_refresh_token()
    agent, ip = _client(request)
    row = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw),
        family_id=family_id or new_id("fam_"),
        expires_at=utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        user_agent=agent,
        ip_address=ip,
    )
    db.add(row)
    await db.flush()
    me = await me_out(db, user)
    out = TokenOut(
        access_token=create_access_token(user),
        refresh_token=raw,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        refresh_expires_in=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600,
        user=me,
        is_super_admin=me.is_super_admin,
        redirect_to=me.redirect_to,
    )
    return out, row


async def rotate(db: AsyncSession, raw_refresh_token: str, request: Request | None = None) -> TokenOut:
    """Swap a refresh token for a new pair. Reusing an already-used token
    (possible theft) revokes every token from that login."""
    row = await token_repository.get_by_hash(db, hash_token(raw_refresh_token))
    if row is None:
        raise UnauthorizedError("Invalid refresh token")
    if row.revoked_at is not None:
        await token_repository.revoke_family(db, row.family_id)
        await db.commit()
        raise UnauthorizedError("Refresh token was already used. Please log in again.")
    if as_utc(row.expires_at) <= utcnow():
        raise UnauthorizedError("Refresh token expired. Please log in again.")
    user = await db.get(User, row.user_id)
    if user is None:
        raise UnauthorizedError("Invalid refresh token")
    reason = blocked_reason(user)
    if reason:
        await token_repository.revoke_all_for_user(db, user.id)
        await db.commit()
        raise ForbiddenError(reason)

    out, new_row = await issue_tokens(db, user, request, family_id=row.family_id)
    row.revoked_at = utcnow()
    row.last_used_at = utcnow()
    row.replaced_by = new_row.id
    user.last_active_at = utcnow()
    await db.commit()
    return out


async def revoke(db: AsyncSession, raw_refresh_token: str) -> None:
    """Log out one device (unknown tokens are ignored)."""
    row = await token_repository.get_by_hash(db, hash_token(raw_refresh_token))
    if row is not None and row.revoked_at is None:
        row.revoked_at = utcnow()
        await db.commit()


async def revoke_all(db: AsyncSession, user_id: str) -> None:
    """Log out everywhere. Caller commits."""
    await token_repository.revoke_all_for_user(db, user_id)
