"""Trending charts: ranked tracks per category, rebuilt from play history,
with Super Admin pins that always stay in place."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..core.database import Base
from ..utils.ids import new_id
from ..utils.time import utcnow
from .base import TrackSnapshot


class TrendingTrack(TrackSnapshot, Base):
    __tablename__ = "trending_tracks"
    __table_args__ = (
        UniqueConstraint("category", "track_id"),
        Index("ix_trending_category_rank", "category", "rank"),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("tr_"))
    # e.g. "tamil" (Home → Trending Now), or a genre name for genre charts.
    category: Mapped[str] = mapped_column(String(120), default="tamil")
    rank: Mapped[int] = mapped_column(Integer, default=0)
    # Plays inside the trending window (auto rows) — 0 for manual rows.
    score: Mapped[float] = mapped_column(Float, default=0)
    # "auto" rows are replaced on every rebuild; "manual" ones are kept.
    origin: Mapped[str] = mapped_column(String(10), default="auto")
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False)
    added_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class TrendingRefresh(Base):
    """When each category was last rebuilt (so GET can rebuild stale charts)."""

    __tablename__ = "trending_refreshes"

    category: Mapped[str] = mapped_column(String(120), primary_key=True)
    window_days: Mapped[int] = mapped_column(Integer, default=7)
    refreshed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
