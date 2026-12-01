"""Super Admin: which official playlists appear on Home, in what order and when."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ..dependencies import catalog_admin, get_db
from ..exceptions import BadRequestError, ConflictError, NotFoundError
from ..models import User
from ..repositories import playlist_repository
from ..schemas import FeaturedPlaylistIn, FeaturedPlaylistOut, FeaturedPlaylistUpdateIn, OrderIn
from ..services.common import log_activity
from ..services.playlists import feature, featured_to_out

router = APIRouter(prefix="/api/admin/featured-playlists", tags=["Featured Playlists (Super Admin)"])


def _check_window(starts_at, ends_at) -> None:
    if starts_at and ends_at and ends_at <= starts_at:
        raise BadRequestError("ends_at must be after starts_at")


@router.get("", response_model=list[FeaturedPlaylistOut])
async def list_featured(_: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    """All featured rows (including scheduled / expired), in Home order."""
    return [featured_to_out(f) for f in await playlist_repository.list_featured(db, active_only=False)]


@router.post("", response_model=FeaturedPlaylistOut, status_code=201)
async def add_featured(body: FeaturedPlaylistIn, admin: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    _check_window(body.starts_at, body.ends_at)
    p = await playlist_repository.get_official(db, body.playlist_id)
    if p is None:
        raise NotFoundError("Official playlist not found")
    if p.featured is not None:
        raise ConflictError("This playlist is already featured")
    f = await feature(db, p, admin.id, body.position, body.starts_at, body.ends_at)
    await log_activity(db, admin.id, f'Featured "{p.title}" on Home')
    await db.commit()
    return featured_to_out(await playlist_repository.get_featured(db, f.id))


@router.patch("/{featured_id}", response_model=FeaturedPlaylistOut)
async def update_featured(
    featured_id: str, body: FeaturedPlaylistUpdateIn, _: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)
):
    f = await playlist_repository.get_featured(db, featured_id)
    if f is None:
        raise NotFoundError("Featured playlist not found")
    changes = body.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(f, field, value)
    _check_window(f.starts_at, f.ends_at)
    await db.commit()
    return featured_to_out(f)


@router.put("/order", response_model=list[FeaturedPlaylistOut])
async def reorder_featured(body: OrderIn, _: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    """Set Home order: ``ids`` are featured row ids, first = top."""
    rows = {f.id: f for f in await playlist_repository.list_featured(db, active_only=False)}
    unknown = [i for i in body.ids if i not in rows]
    if unknown:
        raise NotFoundError(f"Unknown featured ids: {', '.join(unknown[:5])}")
    for pos, fid in enumerate(body.ids):
        rows[fid].position = pos
    for pos, f in enumerate((f for fid, f in rows.items() if fid not in body.ids), start=len(body.ids)):
        f.position = pos
    await db.commit()
    return [featured_to_out(f) for f in sorted(rows.values(), key=lambda f: f.position)]


@router.delete("/{featured_id}", status_code=204)
async def remove_featured(featured_id: str, admin: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    f = await playlist_repository.get_featured(db, featured_id)
    if f is None:
        raise NotFoundError("Featured playlist not found")
    title = f.playlist.title
    await db.delete(f)
    await log_activity(db, admin.id, f'Removed "{title}" from Home')
    await db.commit()
