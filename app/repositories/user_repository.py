"""Queries on the users table."""

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import LoginAttempt, User


async def get(db: AsyncSession, user_id: str) -> User | None:
    return await db.get(User, user_id)


async def get_by_email(db: AsyncSession, email: str) -> User | None:
    return (await db.execute(select(User).where(func.lower(User.email) == email.strip().lower()))).scalar_one_or_none()


def normalize_phone(phone: str) -> str:
    """Digits only, so "+91 98765 43210" and "919876543210" match."""
    return "".join(ch for ch in phone if ch.isdigit())


async def get_by_phone(db: AsyncSession, phone: str) -> User | None:
    digits = normalize_phone(phone)
    if len(digits) < 6:
        return None
    return (await db.execute(select(User).where(User.phone == digits))).scalar_one_or_none()


async def get_by_login(db: AsyncSession, identifier: str) -> User | None:
    """Login with email or phone number."""
    value = identifier.strip()
    return await get_by_email(db, value) if "@" in value else await get_by_phone(db, value)


USER_SORTS = {
    "created_at": User.created_at,
    "last_active_at": User.last_active_at,
    "name": User.name,
    "email": User.email,
}


def filtered(
    q: str = "",
    role: str = "",
    super_admin_id: str = "",
    status: str = "",
    joined_from=None,
    joined_to=None,
):
    """SELECT on users. ``status``: active | banned | suspended."""
    stmt = select(User)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(User.name.ilike(like), User.email.ilike(like), User.phone.ilike(like)))
    if role:
        stmt = stmt.where(User.role == role)
    if super_admin_id:
        stmt = stmt.where(User.super_admin_id == super_admin_id)
    if status == "banned":
        stmt = stmt.where(User.is_banned.is_(True))
    elif status == "suspended":
        stmt = stmt.where(User.is_suspended.is_(True))
    elif status == "active":
        stmt = stmt.where(User.is_banned.is_(False), User.is_suspended.is_(False))
    if joined_from is not None:
        stmt = stmt.where(User.created_at >= joined_from)
    if joined_to is not None:
        stmt = stmt.where(User.created_at <= joined_to)
    return stmt


async def search(db: AsyncSession, q: str = "", role: str = "", super_admin_id: str = "") -> list[User]:
    stmt = filtered(q, role, super_admin_id).order_by(User.created_at.desc())
    return list((await db.execute(stmt)).scalars().all())


async def linked_to(db: AsyncSession, super_admin_id: str) -> list[User]:
    return await search(db, super_admin_id=super_admin_id)


async def count_linked(db: AsyncSession, super_admin_id: str) -> int:
    return await db.scalar(select(func.count()).select_from(User).where(User.super_admin_id == super_admin_id)) or 0


# ---------------- login_attempts
async def recent_failures(db: AsyncSession, identifier: str, since) -> int:
    """Failed attempts since ``since`` that came after the last success."""
    last_ok = await db.scalar(
        select(func.max(LoginAttempt.created_at)).where(LoginAttempt.identifier == identifier, LoginAttempt.success.is_(True))
    )
    stmt = select(func.count()).select_from(LoginAttempt).where(
        LoginAttempt.identifier == identifier, LoginAttempt.success.is_(False), LoginAttempt.created_at >= since
    )
    if last_ok is not None:
        stmt = stmt.where(LoginAttempt.created_at > last_ok)
    return await db.scalar(stmt) or 0


async def login_history(db: AsyncSession, user_id: str, limit: int = 20) -> list[LoginAttempt]:
    rows = await db.execute(
        select(LoginAttempt).where(LoginAttempt.user_id == user_id).order_by(LoginAttempt.created_at.desc()).limit(limit)
    )
    return list(rows.scalars())

