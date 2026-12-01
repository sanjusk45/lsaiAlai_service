"""Trending charts."""

from datetime import datetime

from pydantic import BaseModel, Field

from .track import TrackOut, TrackRef


class TrendingOut(BaseModel):
    id: str
    category: str
    rank: int
    score: float = 0  # plays in the trending window
    origin: str  # "auto" (from plays) | "manual" (added by a Super Admin)
    is_pinned: bool = False
    updated_at: datetime
    track: TrackOut


class TrendingAddIn(TrackRef):
    """Add a track to a chart by hand. For JioSaavn songs send its fields too."""

    track_id: str
    category: str = Field(default="tamil", min_length=1, max_length=120)
    rank: int | None = Field(default=None, ge=1)
    is_pinned: bool = False


class TrendingUpdateIn(BaseModel):
    rank: int | None = Field(default=None, ge=1)
    is_pinned: bool | None = None


class TrendingRefreshOut(BaseModel):
    category: str
    window_days: int
    refreshed_at: datetime
    count: int


class OrderIn(BaseModel):
    """Full list of ids in the new order."""

    ids: list[str]
