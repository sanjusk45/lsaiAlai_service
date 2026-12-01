"""Super Admins: who they are, what they may manage, and which users are
linked to each of them."""

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.security import blocked_reason, hash_password
from ..dependencies import get_db, get_super_admin, require_admin, require_primary_admin
from ..exceptions import BadRequestError, ConflictError, NotFoundError
from ..models import SuperAdmin, User, UserSettings
from ..schemas import SuperAdminCreateIn, SuperAdminDetailOut, SuperAdminOut, SuperAdminUpdateIn, UserOut
from ..services.common import log_activity
from ..services.super_admins import make_super_admin, remove_super_admin, super_admin_out

router = APIRouter(prefix="/api/admin/super-admins", tags=["Super Admins"])


async def _get(db: AsyncSession, super_admin_id: str) -> SuperAdmin:
    sa = await db.get(SuperAdmin, super_admin_id)
    if sa is None:
        raise NotFoundError("Super Admin not found")
    return sa


@router.get("", response_model=list[SuperAdminOut])
async def list_super_admins(_: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(SuperAdmin).order_by(SuperAdmin.is_primary.desc(), SuperAdmin.created_at))).scalars().all()
    return [await super_admin_out(db, sa) for sa in rows]


@router.get("/me", response_model=SuperAdminOut)
async def my_super_admin(sa: SuperAdmin = Depends(get_super_admin), db: AsyncSession = Depends(get_db)):
    """The caller's Super Admin record and permissions (the admin app can hide sections with it)."""
    return await super_admin_out(db, sa)


@router.get("/{super_admin_id}", response_model=SuperAdminDetailOut)
async def super_admin_detail(super_admin_id: str, _: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    """A Super Admin and every user linked to them."""
    sa = await _get(db, super_admin_id)
    users = (
        await db.execute(select(User).where(User.super_admin_id == sa.id).order_by(User.created_at.desc()))
    ).scalars().all()
    return SuperAdminDetailOut(super_admin=await super_admin_out(db, sa), linked_users=[UserOut.model_validate(u) for u in users])


@router.post("", response_model=SuperAdminOut, status_code=201)
async def add_super_admin(
    body: SuperAdminCreateIn,
    me: SuperAdmin = Depends(require_primary_admin),
    db: AsyncSession = Depends(get_db),
):
    """Promote an existing account by email, or create a new admin account
    (send ``name`` and ``password`` too)."""
    user = (await db.execute(select(User).where(func.lower(User.email) == body.email.lower()))).scalar_one_or_none()
    if user is None:
        if not body.name or not body.password:
            raise NotFoundError("No account with this email. Send name and password to create one.")
        user = User(name=body.name.strip(), email=body.email.lower(), password_hash=hash_password(body.password), role="admin")
        user.settings = UserSettings()
        db.add(user)
        await db.flush()
    else:
        reason = blocked_reason(user)
        if reason:
            raise BadRequestError(f"Cannot promote this account: {reason}")
        existing = (await db.execute(select(SuperAdmin).where(SuperAdmin.user_id == user.id))).scalar_one_or_none()
        if existing is not None:
            raise ConflictError("This account is already a Super Admin")
    sa = await make_super_admin(
        db,
        user,
        created_by=me.id,
        can_manage_catalog=body.can_manage_catalog,
        can_manage_users=body.can_manage_users,
        can_manage_reports=body.can_manage_reports,
    )
    sa.display_name = body.display_name or user.name
    await log_activity(db, me.user_id, f"Added Super Admin {user.email}")
    await db.commit()
    return await super_admin_out(db, sa)


@router.patch("/{super_admin_id}", response_model=SuperAdminOut)
async def update_super_admin(
    super_admin_id: str,
    body: SuperAdminUpdateIn,
    me: SuperAdmin = Depends(require_primary_admin),
    db: AsyncSession = Depends(get_db),
):
    sa = await _get(db, super_admin_id)
    changes = body.model_dump(exclude_unset=True)
    if sa.is_primary and any(k.startswith("can_") for k in changes):
        raise BadRequestError("The main Super Admin always has every permission")
    for field, value in changes.items():
        setattr(sa, field, value)
    await log_activity(db, me.user_id, f"Updated Super Admin {sa.display_name or sa.id}")
    await db.commit()
    return await super_admin_out(db, sa)


@router.delete("/{super_admin_id}", status_code=204)
async def delete_super_admin(super_admin_id: str, me: SuperAdmin = Depends(require_primary_admin), db: AsyncSession = Depends(get_db)):
    """Removes Super Admin rights (the account stays, as a normal user).
    Their linked users move to the main Super Admin."""
    sa = await _get(db, super_admin_id)
    if sa.is_primary:
        raise BadRequestError("The main Super Admin cannot be removed")
    name = sa.display_name or sa.id
    await remove_super_admin(db, sa)
    await log_activity(db, me.user_id, f"Removed Super Admin {name}")
    await db.commit()
