"""Who is calling: logged-in user, Super Admin, permissions."""

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.security import blocked_reason, decode_access_token
from ..exceptions import ForbiddenError, UnauthorizedError
from ..models import SuperAdmin, User
from ..repositories import super_admin_repository
from .database import get_db

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/token")
oauth2_optional = OAuth2PasswordBearer(tokenUrl="/api/auth/token", auto_error=False)


async def _user_from_token(token: str, db: AsyncSession) -> User:
    user_id = decode_access_token(token)
    user = await db.get(User, user_id) if user_id else None
    if user is None:
        raise UnauthorizedError()
    reason = blocked_reason(user)
    if reason:
        raise ForbiddenError(reason)
    return user


async def get_current_user(token: str = Depends(oauth2_scheme), db: AsyncSession = Depends(get_db)) -> User:
    return await _user_from_token(token, db)


async def get_optional_user(token: str | None = Depends(oauth2_optional), db: AsyncSession = Depends(get_db)) -> User | None:
    """For public endpoints that personalise when a token is sent."""
    if not token:
        return None
    try:
        return await _user_from_token(token, db)
    except (UnauthorizedError, ForbiddenError):
        return None


async def get_super_admin(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> SuperAdmin:
    """The caller's row in ``super_admins``; only those accounts may use the admin APIs."""
    sa = await super_admin_repository.get_by_user_id(db, user.id) if user.role == "admin" else None
    if sa is None:
        raise ForbiddenError("Super Admin access required")
    return sa


async def require_admin(user: User = Depends(get_current_user), _: SuperAdmin = Depends(get_super_admin)) -> User:
    return user


def require_permission(permission: str):
    """Super Admin with a given permission: can_manage_catalog / can_manage_users / can_manage_reports."""

    async def dependency(user: User = Depends(get_current_user), sa: SuperAdmin = Depends(get_super_admin)) -> User:
        if not sa.can(permission):
            raise ForbiddenError(f"You don't have permission to manage {permission.removeprefix('can_manage_')}")
        return user

    return dependency


async def require_primary_admin(sa: SuperAdmin = Depends(get_super_admin)) -> SuperAdmin:
    """Only the main Super Admin can add, change or remove other Super Admins."""
    if not sa.is_primary:
        raise ForbiddenError("Only the main Super Admin can do this")
    return sa


async def require_moderator(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> User:
    """Moderators, and Super Admins with the reports permission."""
    if user.role == "moderator":
        return user
    if user.role == "admin":
        sa = await super_admin_repository.get_by_user_id(db, user.id)
        if sa is not None and sa.can("can_manage_reports"):
            return user
    raise ForbiddenError("Moderator access required")


catalog_admin = require_permission("can_manage_catalog")
users_admin = require_permission("can_manage_users")
