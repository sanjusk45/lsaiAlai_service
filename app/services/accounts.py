"""What a signed-in account is allowed to open (one login page for users and
Super Admins), and recording login attempts."""

from datetime import timedelta

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import get_settings
from ..exceptions import TooManyRequestsError
from ..models import LoginAttempt, User
from ..repositories import super_admin_repository, user_repository
from ..schemas import MeOut, SuperAdminAccessOut
from ..utils.time import utcnow

settings = get_settings()


async def me_out(db: AsyncSession, user: User) -> MeOut:
    out = MeOut.model_validate(user)
    sa = await super_admin_repository.get_by_user_id(db, user.id) if user.role == "admin" else None
    if sa is not None:
        out.is_super_admin = True
        out.redirect_to = "admin"
        out.super_admin = SuperAdminAccessOut(
            super_admin_id=sa.id,
            is_primary=sa.is_primary,
            can_manage_catalog=sa.can("can_manage_catalog"),
            can_manage_users=sa.can("can_manage_users"),
            can_manage_reports=sa.can("can_manage_reports"),
        )
    return out


async def check_not_locked(db: AsyncSession, identifier: str) -> None:
    """429 after too many wrong passwords for this email/phone in the window."""
    since = utcnow() - timedelta(minutes=settings.LOGIN_LOCK_MINUTES)
    if await user_repository.recent_failures(db, identifier, since) >= settings.LOGIN_MAX_FAILED:
        raise TooManyRequestsError(
            f"Too many failed login attempts. Try again in {settings.LOGIN_LOCK_MINUTES} minutes or reset your password."
        )


def record_attempt(
    db: AsyncSession, identifier: str, user: User | None, success: bool, reason: str, via: str, request: Request | None
) -> None:
    db.add(
        LoginAttempt(
            identifier=identifier,
            user_id=user.id if user else None,
            success=success,
            reason=reason,
            via=via,
            ip_address=(request.client.host if request and request.client else "")[:64],
            user_agent=((request.headers.get("user-agent") if request else "") or "")[:300],
        )
    )
