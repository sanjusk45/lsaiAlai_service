"""Splash / Login / Sign up / Forgot password / Admin login / Profile,
plus access + refresh tokens and signed-in devices."""

import logging
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.security import blocked_reason, hash_password, hash_token, verify_password
from ..dependencies import get_current_user, get_db
from ..exceptions import BadRequestError, ConflictError, ForbiddenError, NotFoundError, UnauthorizedError
from ..models import PasswordResetToken, RefreshToken, User, UserSettings
from ..repositories import super_admin_repository, token_repository, user_repository
from ..schemas import (
    ChangePasswordIn,
    ForgotPasswordIn,
    LoginAttemptOut,
    MeOut,
    MessageOut,
    ProfileUpdateIn,
    RefreshIn,
    RegisterIn,
    ResetPasswordIn,
    SessionOut,
    TokenOut,
    UserOut,
)
from ..services import tokens
from ..services.accounts import check_not_locked, me_out, record_attempt
from ..services.common import log_activity
from ..services.super_admins import link_to_primary
from ..utils.time import as_utc, utcnow

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["Auth"])


async def _fail(db: AsyncSession, identifier: str, user: User | None, reason: str, via: str, request: Request, error: Exception):
    record_attempt(db, identifier, user, False, reason, via, request)
    await db.commit()
    raise error


async def _login(db: AsyncSession, request: Request, login: str, password: str) -> TokenOut:
    """One login for users and Super Admins. ``login`` is an email or phone number.
    The response says where to go next (``redirect_to``: "admin" or "app")."""
    identifier = login.strip().lower()
    via = "app"
    await check_not_locked(db, identifier)
    user = await user_repository.get_by_login(db, identifier)
    if user is None:
        await _fail(db, identifier, None, "unknown_account", via, request, UnauthorizedError("Incorrect email/phone or password"))
    if not verify_password(password, user.password_hash):
        await _fail(db, identifier, user, "bad_password", via, request, UnauthorizedError("Incorrect email/phone or password"))
    reason = blocked_reason(user)
    if reason:
        await _fail(db, identifier, user, "blocked", via, request, ForbiddenError(reason))
    sa = await super_admin_repository.get_by_user_id(db, user.id) if user.role == "admin" else None
    if sa is not None:
        sa.last_login_at = utcnow()
    user.last_active_at = utcnow()
    record_attempt(db, identifier, user, True, "ok", via, request)
    out, _ = await tokens.issue_tokens(db, user, request)
    await log_activity(db, user.id, "Signed in")
    await db.commit()
    return out


@router.post("/register", response_model=UserOut, status_code=201)
async def register(body: RegisterIn, db: AsyncSession = Depends(get_db)):
    if await user_repository.get_by_email(db, body.email):
        raise ConflictError("An account with this email already exists")
    phone = user_repository.normalize_phone(body.phone)
    if phone and await user_repository.get_by_phone(db, phone):
        raise ConflictError("An account with this phone number already exists")
    user = User(
        name=body.name.strip(),
        email=body.email.lower(),
        phone=phone,
        password_hash=hash_password(body.password),
        role="user",
    )
    user.settings = UserSettings()
    await link_to_primary(db, user)
    db.add(user)
    await db.flush()
    await log_activity(db, user.id, "Joined SoundWave")
    await db.commit()
    return user


@router.post("/token", response_model=TokenOut)
async def login(request: Request, form: OAuth2PasswordRequestForm = Depends(), db: AsyncSession = Depends(get_db)):
    """One login page for users **and** Super Admins (OAuth2 form: ``username`` =
    email or phone, ``password``). Returns access + refresh tokens and
    ``redirect_to`` ("admin" for Super Admins, otherwise "app")."""
    return await _login(db, request, form.username, form.password)


@router.post("/refresh", response_model=TokenOut)
async def refresh(body: RefreshIn, request: Request, db: AsyncSession = Depends(get_db)):
    """Swap a refresh token for a new access + refresh token. The old refresh
    token stops working; using it again logs that device out."""
    return await tokens.rotate(db, body.refresh_token, request)


@router.post("/logout", status_code=204)
async def logout(body: RefreshIn, db: AsyncSession = Depends(get_db)):
    """Log out this device (revokes its refresh token)."""
    await tokens.revoke(db, body.refresh_token)


@router.post("/logout-all", status_code=204)
async def logout_all(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Log out every device."""
    await tokens.revoke_all(db, user.id)
    await log_activity(db, user.id, "Logged out of all devices")
    await db.commit()


@router.get("/sessions", response_model=list[SessionOut])
async def sessions(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Signed-in devices."""
    return await token_repository.list_active(db, user.id)


@router.delete("/sessions/{session_id}", status_code=204)
async def end_session(session_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    row = await db.get(RefreshToken, session_id)
    if row is None or row.user_id != user.id:
        raise NotFoundError("Session not found")
    if row.revoked_at is None:
        row.revoked_at = utcnow()
        await db.commit()


@router.get("/me", response_model=MeOut)
async def me(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Splash screen: checks the saved token and says where to go (admin console or app)."""
    user.last_active_at = utcnow()
    await db.commit()
    return await me_out(db, user)


@router.patch("/me", response_model=MeOut)
async def update_me(body: ProfileUpdateIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Edit Profile screen: username, bio, avatar, phone."""
    changes = body.model_dump(exclude_unset=True)
    if "phone" in changes and changes["phone"] is not None:
        phone = user_repository.normalize_phone(changes["phone"])
        other = await user_repository.get_by_phone(db, phone) if phone else None
        if other is not None and other.id != user.id:
            raise ConflictError("An account with this phone number already exists")
        changes["phone"] = phone
    for field, value in changes.items():
        setattr(user, field, value.strip() if isinstance(value, str) else value)
    await log_activity(db, user.id, "Updated profile")
    await db.commit()
    await db.refresh(user)
    return await me_out(db, user)


@router.get("/login-history", response_model=list[LoginAttemptOut])
async def login_history(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Recent sign-ins and failed attempts on this account."""
    return await user_repository.login_history(db, user.id)


@router.post("/change-password", response_model=MessageOut)
async def change_password(body: ChangePasswordIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Also logs out every device; the app should log in again."""
    if not verify_password(body.current_password, user.password_hash):
        raise BadRequestError("Current password is incorrect")
    user.password_hash = hash_password(body.new_password)
    await tokens.revoke_all(db, user.id)
    await log_activity(db, user.id, "Changed password")
    await db.commit()
    return MessageOut(message="Password updated. Please log in again on your other devices.")


@router.post("/forgot-password", response_model=MessageOut)
async def forgot_password(body: ForgotPasswordIn, db: AsyncSession = Depends(get_db)):
    """Always answers the same way so the endpoint can't reveal which emails exist."""
    user = await user_repository.get_by_email(db, body.email)
    if user is not None:
        token = secrets.token_urlsafe(32)
        db.add(PasswordResetToken(user_id=user.id, token_hash=hash_token(token), expires_at=utcnow() + timedelta(hours=1)))
        await db.commit()
        # No email service is configured yet: hook your mailer in here and
        # send the link containing `token`. It is never returned by the API.
        log.info("Password reset requested for user %s (email delivery not configured)", user.id)
    return MessageOut(message="If an account exists, a reset link has been sent.")


@router.post("/reset-password", response_model=MessageOut)
async def reset_password(body: ResetPasswordIn, db: AsyncSession = Depends(get_db)):
    row = (
        await db.execute(select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(body.token)))
    ).scalar_one_or_none()
    if row is None or row.used or as_utc(row.expires_at) < utcnow():
        raise BadRequestError("This reset link is invalid or has expired")
    user = await db.get(User, row.user_id)
    if user is None:
        raise BadRequestError("This reset link is invalid or has expired")
    user.password_hash = hash_password(body.new_password)
    row.used = True
    await tokens.revoke_all(db, user.id)
    await log_activity(db, user.id, "Reset password")
    await db.commit()
    return MessageOut(message="Password has been reset. Please log in.")
