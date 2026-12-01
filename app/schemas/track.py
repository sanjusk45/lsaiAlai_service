"""Tracks: one shape for Super Admin uploads and JioSaavn songs."""

from pydantic import BaseModel, model_validator


# ---------------- Tracks ----------------
class TrackOut(BaseModel):
    """Same shape for database tracks and JioSaavn songs."""

    id: str
    title: str
    artist: str
    album: str = ""
    album_id: str = ""
    artist_ids: list[str] = []
    genre: str = ""
    duration: int = 0  # seconds (same as duration_seconds)
    duration_seconds: int = 0
    cover_url: str = ""
    audio_url: str = ""
    language: str = ""
    has_lyrics: bool = False
    play_count: int = 0
    source: str  # "Admin Supabase" | "JioSaavn"

    @model_validator(mode="after")
    def _same_duration(self) -> "TrackOut":
        # Keep both names filled so either can be used by clients.
        if not self.duration:
            self.duration = self.duration_seconds
        elif not self.duration_seconds:
            self.duration_seconds = self.duration
        return self


class TrackRef(BaseModel):
    """Body used when saving a track the server may not know (a JioSaavn song)."""

    title: str = ""
    artist: str = ""
    album: str = ""
    cover_url: str = ""
    audio_url: str = ""
    duration_seconds: int = 0
    source: str = ""


class TrackPage(BaseModel):
    items: list[TrackOut]
    page: int = 0
    limit: int = 0
    has_more: bool = False


class LyricsOut(BaseModel):
    track_id: str
    lyrics: str
    source: str
