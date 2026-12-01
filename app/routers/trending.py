"""Trending charts: public chart for Home → Trending Now, and Super Admin
controls to rebuild, add, pin, reorder or remove entries."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from ..dependencies import catalog_admin, get_db
from ..exceptions import ConflictError, NotFoundError
from ..models import TrendingTrack, User
from ..repositories import trending_repository
from ..schemas import OrderIn, TrendingAddIn, TrendingOut, TrendingRefreshOut, TrendingUpdateIn
from ..services import trending as trending_service
from ..services.common import log_activity, resolve_track, snapshot_to_out

router = APIRouter(prefix="/api/trending", tags=["Trending"])
admin_router = APIRouter(prefix="/api/admin/trending", tags=["Trending (Super Admin)"])


def to_out(row: TrendingTrack) -> TrendingOut:
    return TrendingOut(
        id=row.id,
        category=row.category,
        rank=row.rank,
        score=row.score,
        origin=row.origin,
        is_pinned=row.is_pinned,
        updated_at=row.updated_at,
        track=snapshot_to_out(row),
    )


# ---------------- public
@router.get("", response_model=list[TrendingOut])
async def get_chart(
    category: str = trending_service.DEFAULT_CATEGORY,
    limit: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """Ranked chart. Rebuilt from the last week's plays when older than an hour."""
    return [to_out(r) for r in await trending_service.chart(db, category, limit)]


@router.get("/categories", response_model=list[str])
async def get_categories(db: AsyncSession = Depends(get_db)):
    cats = await trending_repository.categories(db)
    return cats or [trending_service.DEFAULT_CATEGORY]


# ---------------- Super Admin
async def _reranked(db: AsyncSession, category: str) -> list[TrendingTrack]:
    rows = await trending_repository.list_chart(db, category)
    trending_service.rerank(rows)
    return sorted(rows, key=lambda r: r.rank)


@admin_router.get("", response_model=list[TrendingOut])
async def admin_chart(
    category: str = trending_service.DEFAULT_CATEGORY,
    origin: str = Query("", pattern="^(|auto|manual)$"),
    pinned: bool | None = None,
    _: User = Depends(catalog_admin),
    db: AsyncSession = Depends(get_db),
):
    """Whole chart without rebuilding it. Filter by ``origin`` and ``pinned``."""
    rows = await trending_repository.list_chart(db, category)
    rows = [r for r in rows if (not origin or r.origin == origin) and (pinned is None or r.is_pinned == pinned)]
    return [to_out(r) for r in rows]


@admin_router.post("/refresh", response_model=TrendingRefreshOut)
async def refresh_chart(
    category: str = trending_service.DEFAULT_CATEGORY,
    window_days: int = Query(trending_service.DEFAULT_WINDOW_DAYS, ge=1, le=90),
    admin: User = Depends(catalog_admin),
    db: AsyncSession = Depends(get_db),
):
    """Rebuild now from the last ``window_days`` of plays (manual rows are kept)."""
    rows = await trending_service.rebuild(db, category, window_days)
    await log_activity(db, admin.id, f"Rebuilt trending chart '{category}'")
    await db.commit()
    refresh = await trending_repository.last_refresh(db, category)
    return TrendingRefreshOut(category=category, window_days=window_days, refreshed_at=refresh.refreshed_at, count=len(rows))


@admin_router.post("", response_model=TrendingOut, status_code=201)
async def add_to_chart(body: TrendingAddIn, admin: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    """Add a track by hand (kept on every rebuild). Pin it to hold its rank."""
    existing = await trending_repository.get_by_track(db, body.category, body.track_id)
    if existing is not None and existing.origin == "manual":
        raise ConflictError("This track is already in the chart")
    snap = await resolve_track(db, body.track_id, body)
    if existing is not None:  # promote an auto row to manual
        row = existing
    else:
        row = TrendingTrack(category=body.category, **snap)
        db.add(row)
    row.origin = "manual"
    row.is_pinned = body.is_pinned
    row.rank = body.rank or 10**6  # no rank: after the other manual rows
    row.added_by = admin.id
    await db.flush()
    await _reranked(db, body.category)
    await log_activity(db, admin.id, f'Added "{snap["title"]}" to trending')
    await db.commit()
    return to_out(row)


@admin_router.patch("/{row_id}", response_model=TrendingOut)
async def update_entry(row_id: str, body: TrendingUpdateIn, _: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    """Change rank and/or pin. Editing an auto row turns it into a manual one."""
    row = await trending_repository.get(db, row_id)
    if row is None:
        raise NotFoundError("Trending entry not found")
    if body.is_pinned is not None:
        row.is_pinned = body.is_pinned
    if body.rank is not None:
        row.rank = body.rank
        row.is_pinned = True if body.is_pinned is None else row.is_pinned
    row.origin = "manual"
    await _reranked(db, row.category)
    await db.commit()
    return to_out(row)


@admin_router.put("/order", response_model=list[TrendingOut])
async def reorder_chart(
    body: OrderIn,
    category: str = trending_service.DEFAULT_CATEGORY,
    _: User = Depends(catalog_admin),
    db: AsyncSession = Depends(get_db),
):
    """Set the exact order: listed entries are pinned at those ranks."""
    rows = {r.id: r for r in await trending_repository.list_chart(db, category)}
    unknown = [i for i in body.ids if i not in rows]
    if unknown:
        raise NotFoundError(f"Unknown trending ids: {', '.join(unknown[:5])}")
    for rank, row_id in enumerate(body.ids, start=1):
        rows[row_id].rank = rank
        rows[row_id].is_pinned = True
        rows[row_id].origin = "manual"
    ordered = await _reranked(db, category)
    await db.commit()
    return [to_out(r) for r in ordered]


@admin_router.delete("/{row_id}", status_code=204)
async def remove_entry(row_id: str, admin: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    """Remove from the chart. An auto row may come back on the next rebuild if still popular."""
    row = await trending_repository.get(db, row_id)
    if row is None:
        raise NotFoundError("Trending entry not found")
    category, title = row.category, row.title
    await db.delete(row)
    await db.flush()
    await _reranked(db, category)
    await log_activity(db, admin.id, f'Removed "{title}" from trending')
    await db.commit()
