"""Building trending charts from play_history.

* ``auto`` rows come from plays in the last ``window_days`` and are replaced on
  every rebuild.
* ``manual`` rows are added by a Super Admin and survive rebuilds; pinned ones
  keep their exact rank.
"""

from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from ..models import TrendingRefresh, TrendingTrack
from ..repositories import trending_repository
from ..utils.time import as_utc, utcnow

DEFAULT_CATEGORY = "tamil"
DEFAULT_WINDOW_DAYS = 7
CHART_SIZE = 50
STALE_AFTER = timedelta(hours=1)


def rerank(rows: list[TrendingTrack]) -> None:
    """Pinned rows keep their rank; everything else fills the free slots,
    manual before auto, then by score."""
    pinned = sorted((r for r in rows if r.is_pinned), key=lambda r: r.rank or 10**6)
    others = sorted(
        (r for r in rows if not r.is_pinned),
        key=lambda r: (r.origin != "manual", r.rank if r.origin == "manual" else 0, -r.score),
    )
    taken: set[int] = set()
    for r in pinned:
        rank = max(1, r.rank or 1)
        while rank in taken:
            rank += 1
        r.rank = rank
        taken.add(rank)
    slot = 1
    for r in others:
        while slot in taken:
            slot += 1
        r.rank = slot
        taken.add(slot)
    # Close any gaps (e.g. after a delete) so ranks always run 1, 2, 3, ...
    for new_rank, r in enumerate(sorted(rows, key=lambda r: r.rank), start=1):
        r.rank = new_rank


async def rebuild(db: AsyncSession, category: str = DEFAULT_CATEGORY, window_days: int = DEFAULT_WINDOW_DAYS) -> list[TrendingTrack]:
    """Recompute a chart. Caller commits."""
    await trending_repository.delete_auto(db, category)
    await db.flush()
    manual = await trending_repository.list_chart(db, category)
    manual_ids = {r.track_id for r in manual}

    genre = None if category == DEFAULT_CATEGORY else category
    top = await trending_repository.top_played(db, utcnow() - timedelta(days=window_days), CHART_SIZE, genre=genre)
    plays = {snap.track_id: count for snap, count in top}
    for r in manual:  # keep manual rows' score current for display
        r.score = float(plays.get(r.track_id, 0))

    auto: list[TrendingTrack] = []
    for snap, count in top:
        if snap.track_id in manual_ids:
            continue
        auto.append(
            TrendingTrack(
                category=category,
                track_id=snap.track_id,
                title=snap.title,
                artist=snap.artist,
                album=snap.album,
                cover_url=snap.cover_url,
                audio_url=snap.audio_url,
                duration_seconds=snap.duration_seconds,
                source=snap.source,
                score=float(count),
                origin="auto",
            )
        )
    rows = manual + auto
    rerank(rows)
    db.add_all(auto)

    refresh = await trending_repository.last_refresh(db, category)
    if refresh is None:
        db.add(TrendingRefresh(category=category, window_days=window_days, refreshed_at=utcnow()))
    else:
        refresh.window_days = window_days
        refresh.refreshed_at = utcnow()
    await db.flush()
    return sorted(rows, key=lambda r: r.rank)


async def chart(db: AsyncSession, category: str = DEFAULT_CATEGORY, limit: int = 20) -> list[TrendingTrack]:
    """The chart, rebuilt first when it is older than an hour."""
    refresh = await trending_repository.last_refresh(db, category)
    if refresh is None or utcnow() - as_utc(refresh.refreshed_at) > STALE_AFTER:
        await rebuild(db, category, refresh.window_days if refresh else DEFAULT_WINDOW_DAYS)
        await db.commit()
    return await trending_repository.list_chart(db, category, limit)
