"""Login, sign-up, profile and password bodies."""

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from .common import ORM


# ---------------- Auth & users ----------------
class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    phone: str = Field(default="", max_length=30)
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)


class UserOut(ORM):
    id: str
    name: str
    email: str
    phone: str = ""
    role: str
    avatar_url: str = ""
    bio: str = ""
    is_banned: bool = False
    is_suspended: bool = False
    created_at: datetime | None = None
    last_active_at: datetime | None = None
    super_admin_id: str | None = None


class SuperAdminAccessOut(BaseModel):
    """What a Super Admin may open in the admin console."""

    super_admin_id: str
    is_primary: bool
    can_manage_catalog: bool
    can_manage_users: bool
    can_manage_reports: bool


class MeOut(UserOut):
    """The signed-in user plus where one shared login page should send them."""

    is_super_admin: bool = False
    super_admin: SuperAdminAccessOut | None = None
    redirect_to: str = "app"  # "admin" (Super Admin console) | "app" (music app)


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int  # seconds until access_token expires
    refresh_expires_in: int  # seconds until refresh_token expires
    user: MeOut
    # Same values as user.*, at the top level for convenience.
    is_super_admin: bool = False
    redirect_to: str = "app"


class LoginAttemptOut(ORM):
    identifier: str
    success: bool
    reason: str
    via: str
    ip_address: str
    user_agent: str
    created_at: datetime


class RefreshIn(BaseModel):
    refresh_token: str = Field(min_length=20)


class SessionOut(ORM):
    """A signed-in device (one active refresh token)."""

    id: str
    user_agent: str
    ip_address: str
    created_at: datetime
    last_used_at: datetime | None = None
    expires_at: datetime


class ProfileUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    bio: str | None = Field(default=None, max_length=500)
    avatar_url: str | None = None
    phone: str | None = Field(default=None, max_length=30)


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=6, max_length=128)


class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    token: str
    new_password: str = Field(min_length=6, max_length=128)
