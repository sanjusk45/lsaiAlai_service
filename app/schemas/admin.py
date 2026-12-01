"""Super Admin Studio bodies."""

from datetime import datetime

from pydantic import BaseModel, Field

from .auth import UserOut
from .common import ORM, Role
from .report import ScanLogOut
from .track import TrackOut


# ---------------- Admin ----------------
class DashboardOut(BaseModel):
    total_users: int
    total_songs: int
    streams_today: int
    streams_this_month: int
    storage_used_mb: float
    storage_quota_mb: float
    open_reports: int
    top_tracks: list[TrackOut]
    scan_alerts: list[ScanLogOut]


class TrackUpdateIn(BaseModel):
    title: str | None = None
    artist: str | None = None
    album: str | None = None
    genre: str | None = None
    duration_seconds: int | None = Field(default=None, ge=0)
    lyrics: str | None = None
    cover_url: str | None = None  # switch to an existing image URL


class RoleIn(BaseModel):
    role: Role


class BanIn(BaseModel):
    banned: bool | None = None  # omit to toggle


class SuspendIn(BaseModel):
    suspended: bool | None = None  # omit to toggle


class ActivityOut(ORM):
    action: str
    created_at: datetime


class UserDetailOut(BaseModel):
    user: UserOut
    total_streams: int
    liked_count: int
    playlist_count: int
    recent_activity: list[ActivityOut]
