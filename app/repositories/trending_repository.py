"""Queries on trending_tracks / trending_refreshes and the play counts that feed them."""

from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import PlayHistory, Track, TrendingRefresh, TrendingTrack


async def list_chart(db: AsyncSession, category: str, limit: int | None = None) -> list[TrendingTrack]:
    stmt = select(TrendingTrack).where(TrendingTrack.category == category).order_by(TrendingTrack.rank)
    if limit:
        stmt = stmt.limit(limit)
    return list((await db.execute(stmt)).scalars())


async def categories(db: AsyncSession) -> list[str]:
    return list((await db.execute(select(TrendingTrack.category).distinct().order_by(TrendingTrack.category))).scalars())


async def get(db: AsyncSession, row_id: str) -> TrendingTrack | None:
    return await db.get(TrendingTrack, row_id)


async def get_by_track(db: AsyncSession, category: str, track_id: str) -> TrendingTrack | None:
    return (
        await db.execute(select(TrendingTrack).where(TrendingTrack.category == category, TrendingTrack.track_id == track_id))
    ).scalar_one_or_none()


async def delete_auto(db: AsyncSession, category: str) -> None:
    await db.execute(delete(TrendingTrack).where(TrendingTrack.category == category, TrendingTrack.origin == "auto"))


async def last_refresh(db: AsyncSession, category: str) -> TrendingRefresh | None:
    return await db.get(TrendingRefresh, category)


async def top_played(db: AsyncSession, since: datetime, limit: int, genre: str | None = None) -> list[tuple[PlayHistory, int]]:
    """Most-played tracks since ``since`` with their play counts, newest
    snapshot row per track (for title/cover). ``genre`` limits to Super Admin
    tracks of that genre."""
    stmt = (
        select(PlayHistory.track_id, func.count().label("plays"), func.max(PlayHistory.id).label("last_id"))
        .where(PlayHistory.played_at >= since)
        .group_by(PlayHistory.track_id)
        .order_by(func.count().desc())
        .limit(limit)
    )
    if genre:
        stmt = stmt.join(Track, Track.id == PlayHistory.track_id).where(Track.genre == genre)
    rows = (await db.execute(stmt)).all()
    if not rows:
        return []
    snaps = {
        h.id: h for h in (await db.execute(select(PlayHistory).where(PlayHistory.id.in_([r.last_id for r in rows])))).scalars()
    }
    return [(snaps[r.last_id], r.plays) for r in rows if r.last_id in snaps]
