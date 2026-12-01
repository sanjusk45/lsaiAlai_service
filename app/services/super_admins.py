"""Super Admin rules: who is a Super Admin and which users are linked to whom.
Queries live in ``repositories.super_admin_repository``."""

from sqlalchemy.ext.asyncio import AsyncSession

from ..models import SuperAdmin, User
from ..repositories import super_admin_repository, user_repository
from ..schemas import SuperAdminOut


async def link_to_primary(db: AsyncSession, user: User) -> None:
    """New accounts are linked to the main Super Admin."""
    primary = await super_admin_repository.get_primary(db)
    if primary is not None and user.role != "admin":
        user.super_admin_id = primary.id


async def link_unlinked_users(db: AsyncSession) -> int:
    """Links every non-admin user without a Super Admin to the main one."""
    primary = await super_admin_repository.get_primary(db)
    if primary is None:
        return 0
    return await super_admin_repository.link_unlinked_users(db, primary.id)


async def make_super_admin(db: AsyncSession, user: User, created_by: str | None = None, **perms) -> SuperAdmin:
    """Gives ``user`` the admin role and a super_admins row (idempotent)."""
    sa = await super_admin_repository.get_by_user_id(db, user.id)
    if sa is None:
        sa = SuperAdmin(user_id=user.id, display_name=user.name, created_by=created_by, **perms)
        db.add(sa)
    user.role = "admin"
    user.super_admin_id = None  # admins are not managed by another admin
    await db.flush()
    return sa


async def remove_super_admin(db: AsyncSession, sa: SuperAdmin, new_role: str = "user") -> None:
    """Drops Super Admin rights; that admin's users move to the main Super Admin."""
    primary = await super_admin_repository.get_primary(db)
    target = primary.id if primary is not None and primary.id != sa.id else None
    await super_admin_repository.move_users(db, sa.id, target)
    user = await user_repository.get(db, sa.user_id)
    await db.delete(sa)
    if user is not None:
        user.role = new_role
        user.super_admin_id = target
    await db.flush()


async def super_admin_out(db: AsyncSession, sa: SuperAdmin) -> SuperAdminOut:
    user = await user_repository.get(db, sa.user_id)
    return SuperAdminOut(
        id=sa.id,
        user_id=sa.user_id,
        name=user.name if user else "",
        email=user.email if user else "",
        display_name=sa.display_name,
        is_primary=sa.is_primary,
        can_manage_catalog=sa.can("can_manage_catalog"),
        can_manage_users=sa.can("can_manage_users"),
        can_manage_reports=sa.can("can_manage_reports"),
        linked_user_count=await user_repository.count_linked(db, sa.id),
        created_at=sa.created_at,
        last_login_at=sa.last_login_at,
    )
