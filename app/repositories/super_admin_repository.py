"""Queries on the super_admins table and the user → Super Admin link."""

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import SuperAdmin, User


async def get(db: AsyncSession, super_admin_id: str) -> SuperAdmin | None:
    return await db.get(SuperAdmin, super_admin_id)


async def get_by_user_id(db: AsyncSession, user_id: str) -> SuperAdmin | None:
    return (await db.execute(select(SuperAdmin).where(SuperAdmin.user_id == user_id))).scalar_one_or_none()


async def get_primary(db: AsyncSession) -> SuperAdmin | None:
    return (
        await db.execute(select(SuperAdmin).where(SuperAdmin.is_primary).order_by(SuperAdmin.created_at).limit(1))
    ).scalar_one_or_none()


async def list_all(db: AsyncSession) -> list[SuperAdmin]:
    return list((await db.execute(select(SuperAdmin).order_by(SuperAdmin.is_primary.desc(), SuperAdmin.created_at))).scalars())


async def link_unlinked_users(db: AsyncSession, super_admin_id: str) -> int:
    result = await db.execute(
        update(User).where(User.super_admin_id.is_(None), User.role != "admin").values(super_admin_id=super_admin_id)
    )
    return result.rowcount or 0


async def move_users(db: AsyncSession, from_id: str, to_id: str | None) -> None:
    await db.execute(update(User).where(User.super_admin_id == from_id).values(super_admin_id=to_id))
