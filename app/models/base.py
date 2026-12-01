"""Shared column mixin for tables that keep a copy of a track's display fields."""

from sqlalchemy import Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column


class TrackSnapshot:
    """Copy of a track's display fields, so lists also work for JioSaavn songs."""

    track_id: Mapped[str] = mapped_column(String(80), index=True)
    title: Mapped[str] = mapped_column(String(300), default="")
    artist: Mapped[str] = mapped_column(String(300), default="")
    album: Mapped[str] = mapped_column(String(300), default="")
    cover_url: Mapped[str] = mapped_column(Text, default="")
    audio_url: Mapped[str] = mapped_column(Text, default="")
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0)
    source: Mapped[str] = mapped_column(String(40), default="")
