"""Follows and user settings."""

from datetime import datetime

from pydantic import BaseModel, Field

from .common import AudioQuality, ORM


class FollowIn(BaseModel):
    name: str = ""
    photo_url: str = ""


class FollowedArtistOut(ORM):
    artist_id: str
    name: str
    photo_url: str = ""
    created_at: datetime


class SettingsOut(ORM):
    audio_quality: str
    wifi_only_downloads: bool
    explicit_content: bool
    push_notifications: bool
    volume: float


class SettingsIn(BaseModel):
    audio_quality: AudioQuality | None = None
    wifi_only_downloads: bool | None = None
    explicit_content: bool | None = None
    push_notifications: bool | None = None
    volume: float | None = Field(default=None, ge=0, le=1)
