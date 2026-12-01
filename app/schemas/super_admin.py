"""Super Admin accounts and the users linked to them."""

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from .auth import UserOut


class SuperAdminOut(BaseModel):
    id: str
    user_id: str
    name: str
    email: str
    display_name: str
    is_primary: bool
    can_manage_catalog: bool
    can_manage_users: bool
    can_manage_reports: bool
    linked_user_count: int = 0
    created_at: datetime
    last_login_at: datetime | None = None


class SuperAdminCreateIn(BaseModel):
    """Promote an existing account (email only) or create a new one (with name + password)."""

    email: EmailStr
    name: str | None = Field(default=None, min_length=1, max_length=120)
    password: str | None = Field(default=None, min_length=8, max_length=128)
    display_name: str = ""
    can_manage_catalog: bool = True
    can_manage_users: bool = True
    can_manage_reports: bool = True


class SuperAdminUpdateIn(BaseModel):
    display_name: str | None = None
    can_manage_catalog: bool | None = None
    can_manage_users: bool | None = None
    can_manage_reports: bool | None = None


class SuperAdminDetailOut(BaseModel):
    super_admin: SuperAdminOut
    linked_users: list[UserOut]


class AssignSuperAdminIn(BaseModel):
    super_admin_id: str
