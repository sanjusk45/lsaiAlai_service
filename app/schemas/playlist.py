"""User, official, featured and saved playlists."""

from datetime import datetime

from pydantic import BaseModel, Field

from .common import ORM
from .track import TrackRef


# ---------------- Playlists ----------------
class PlaylistSongOut(ORM):
    track_id: str
    title: str
    artist: str
    album: str = ""
    cover_url: str = ""
    audio_url: str = ""
    duration_seconds: int = 0
    source: str = ""
    position: int = 0


class PlaylistOut(BaseModel):
    id: str
    title: str
    description: str = ""
    cover_url: str = ""
    is_official: bool = False
    is_featured: bool = False
    owner_id: str | None = None
    song_count: int = 0
    songs: list[PlaylistSongOut] = []


class PlaylistCreateIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    cover_url: str = ""


class PlaylistUpdateIn(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    cover_url: str | None = None


class OfficialPlaylistIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = ""
    cover_url: str = ""
    is_featured: bool = False
    track_ids: list[str] = []


class AddSongIn(TrackRef):
    track_id: str


class ReorderIn(BaseModel):
    track_ids: list[str]


class FeaturedPlaylistOut(BaseModel):
    id: str
    playlist_id: str
    position: int
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    is_active: bool
    playlist: PlaylistOut


class FeaturedPlaylistIn(BaseModel):
    playlist_id: str
    position: int | None = Field(default=None, ge=0)  # default: last
    starts_at: datetime | None = None  # show from (optional)
    ends_at: datetime | None = None  # hide after (optional)


class FeaturedPlaylistUpdateIn(BaseModel):
    position: int | None = Field(default=None, ge=0)
    starts_at: datetime | None = None
    ends_at: datetime | None = None

