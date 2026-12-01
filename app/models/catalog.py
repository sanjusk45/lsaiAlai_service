"""Super Admin catalog: artists, albums, genres/moods and uploaded tracks."""

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..core.database import Base
from ..utils.ids import new_id
from ..utils.time import utcnow


# --------------------------------------------------------------------------
# Catalog (managed by the Super Admin)
# --------------------------------------------------------------------------
class Artist(Base):
    __tablename__ = "artists"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("ar_"))
    name: Mapped[str] = mapped_column(String(200), index=True)
    photo_url: Mapped[str] = mapped_column(Text, default="")
    photo_path: Mapped[str] = mapped_column(Text, default="")
    bio: Mapped[str] = mapped_column(Text, default="")
    monthly_listeners: Mapped[int] = mapped_column(Integer, default=0)
    saavn_artist_id: Mapped[str] = mapped_column(String(60), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Album(Base):
    __tablename__ = "albums"
    __table_args__ = (Index("ix_albums_artist_id", "artist_id"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("al_"))
    title: Mapped[str] = mapped_column(String(300), index=True)
    artist_name: Mapped[str] = mapped_column(String(300), default="")
    artist_id: Mapped[str | None] = mapped_column(ForeignKey("artists.id", ondelete="SET NULL"), nullable=True)
    cover_url: Mapped[str] = mapped_column(Text, default="")
    cover_path: Mapped[str] = mapped_column(Text, default="")
    release_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    label: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Genre(Base):
    __tablename__ = "genres"
    __table_args__ = (Index("ix_genres_mood_order", "is_mood", "sort_order"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("g_"))
    name: Mapped[str] = mapped_column(String(120), unique=True)
    # ARGB colours like 0xFFE8115B are larger than a 32-bit INTEGER.
    color_value: Mapped[int] = mapped_column(BigInteger, default=0xFF1DB954)
    is_mood: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class MoodGenre(Base):
    """Which genres a mood (Chill, Workout...) pulls songs from."""

    __tablename__ = "mood_genres"
    __table_args__ = (UniqueConstraint("mood_id", "genre_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    mood_id: Mapped[str] = mapped_column(ForeignKey("genres.id", ondelete="CASCADE"), index=True)
    genre_id: Mapped[str] = mapped_column(ForeignKey("genres.id", ondelete="CASCADE"))


class Track(Base):
    __tablename__ = "tracks"
    __table_args__ = (
        Index("ix_tracks_play_count", "play_count"),
        Index("ix_tracks_created", "created_at"),
        Index("ix_tracks_album", "album"),
        Index("ix_tracks_genre_plays", "genre", "play_count"),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("sb_"))
    title: Mapped[str] = mapped_column(String(300), index=True)
    artist: Mapped[str] = mapped_column(String(300), index=True)
    album: Mapped[str] = mapped_column(String(300), default="")
    genre: Mapped[str] = mapped_column(String(120), default="")
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0)
    audio_url: Mapped[str] = mapped_column(Text)
    audio_path: Mapped[str] = mapped_column(Text, default="")
    cover_url: Mapped[str] = mapped_column(Text, default="")
    cover_path: Mapped[str] = mapped_column(Text, default="")
    lyrics: Mapped[str] = mapped_column(Text, default="")
    file_size_mb: Mapped[float] = mapped_column(Float, default=0)
    play_count: Mapped[int] = mapped_column(Integer, default=0)
    uploaded_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
