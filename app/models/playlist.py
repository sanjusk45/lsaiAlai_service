"""Playlists: user and official playlists, their songs, which official
playlists are featured on Home, and which playlists users saved."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.database import Base
from ..utils.ids import new_id
from ..utils.time import as_utc, utcnow
from .base import TrackSnapshot


class Playlist(Base):
    __tablename__ = "playlists"
    __table_args__ = (
        Index("ix_playlists_owner_created", "owner_id", "created_at"),
        Index("ix_playlists_official_created", "is_official", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("pl_"))
    owner_id: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    cover_url: Mapped[str] = mapped_column(Text, default="")
    # Curated by a Super Admin rather than created by a user.
    is_official: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    songs: Mapped[list["PlaylistSong"]] = relationship(
        back_populates="playlist", cascade="all, delete-orphan", order_by="PlaylistSong.position"
    )
    featured: Mapped["FeaturedPlaylist | None"] = relationship(
        back_populates="playlist", cascade="all, delete-orphan", uselist=False, lazy="selectin"
    )

    @property
    def is_featured(self) -> bool:
        return self.featured is not None and self.featured.is_active()


class PlaylistSong(TrackSnapshot, Base):
    __tablename__ = "playlist_songs"
    __table_args__ = (
        UniqueConstraint("playlist_id", "track_id"),
        Index("ix_playlist_songs_playlist_position", "playlist_id", "position"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    playlist_id: Mapped[str] = mapped_column(ForeignKey("playlists.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer, default=0)
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    playlist: Mapped[Playlist] = relationship(back_populates="songs")


class FeaturedPlaylist(Base):
    """Official playlists pinned to the user Home screen, in order, optionally
    only between ``starts_at`` and ``ends_at``."""

    __tablename__ = "featured_playlists"
    __table_args__ = (Index("ix_featured_playlists_position", "position"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("fp_"))
    playlist_id: Mapped[str] = mapped_column(ForeignKey("playlists.id", ondelete="CASCADE"), unique=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    playlist: Mapped[Playlist] = relationship(back_populates="featured")

    def is_active(self, now: datetime | None = None) -> bool:
        now = now or utcnow()
        if self.starts_at is not None and as_utc(self.starts_at) > now:
            return False
        if self.ends_at is not None and as_utc(self.ends_at) <= now:
            return False
        return True


class SavedPlaylist(Base):
    """Official playlists a user added to their library."""

    __tablename__ = "saved_playlists"
    __table_args__ = (
        UniqueConstraint("user_id", "playlist_id"),
        Index("ix_saved_playlists_user_created", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    playlist_id: Mapped[str] = mapped_column(ForeignKey("playlists.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
