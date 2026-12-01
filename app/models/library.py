"""Personal library: likes, downloads, play history and follows."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..core.database import Base
from .base import TrackSnapshot
from ..utils.time import utcnow


# --------------------------------------------------------------------------
# Personal library
# --------------------------------------------------------------------------
class LikedSong(TrackSnapshot, Base):
    __tablename__ = "liked_songs"
    __table_args__ = (
        UniqueConstraint("user_id", "track_id"),
        Index("ix_liked_songs_user_created", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Download(TrackSnapshot, Base):
    __tablename__ = "downloads"
    __table_args__ = (
        UniqueConstraint("user_id", "track_id"),
        Index("ix_downloads_user_created", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PlayHistory(TrackSnapshot, Base):
    """One row per play: powers Recently Played, streams today/month and trending."""

    __tablename__ = "play_history"
    __table_args__ = (
        Index("ix_play_history_user_played", "user_id", "played_at"),
        Index("ix_play_history_track_played", "track_id", "played_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    played_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class FollowedArtist(Base):
    __tablename__ = "followed_artists"
    __table_args__ = (
        UniqueConstraint("user_id", "artist_id"),
        Index("ix_followed_artists_user_created", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Our artist id (ar_...) or a JioSaavn artist id (saavn_...)
    artist_id: Mapped[str] = mapped_column(String(80))
    name: Mapped[str] = mapped_column(String(200), default="")
    photo_url: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
