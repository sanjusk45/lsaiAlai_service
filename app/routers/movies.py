"""Movies: browse with filters (year, hero, music director...), movie pages
with cast and songs, and Super Admin management."""

from datetime import date

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from ..dependencies import catalog_admin, get_db
from ..exceptions import ConflictError, NotFoundError
from ..models import Artist, Movie, User
from ..repositories import movie_repository
from ..schemas import (
    CastIn,
    CastRole,
    MovieDetailOut,
    MovieImportIn,
    MovieIn,
    MovieOut,
    MovieTrackIn,
    MovieUpdateIn,
    OrderIn,
    TrackOut,
)
from ..services import movies as movie_service
from ..services import saavn_engine as saavn
from ..services.common import log_activity, resolve_track
from ..utils.pagination import PageParams, apply_sort, page_params, paginate

router = APIRouter(prefix="/api/movies", tags=["Movies"])
admin_router = APIRouter(prefix="/api/admin/movies", tags=["Movies (Super Admin)"])


async def _movie(db: AsyncSession, movie_id: str) -> Movie:
    m = await movie_repository.get(db, movie_id)
    if m is None:
        raise NotFoundError("Movie not found")
    return m


# ================= public
@router.get("", response_model=list[MovieOut])
async def list_movies(
    response: Response,
    q: str = "",
    year: int | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    language: str = "",
    genre: str = "",
    status: str = Query("", pattern="^(|released|upcoming)$"),
    hero_id: str = Query("", description="Movies with this artist as hero"),
    artist_id: str = Query("", description="Movies with this artist in any role (or in `role`)"),
    role: CastRole | None = None,
    director: str = "",
    music_director: str = "",
    sort: str = Query("-release_year", description="release_year, release_date, title, created_at; prefix - for descending"),
    params: PageParams = Depends(page_params),
    db: AsyncSession = Depends(get_db),
):
    stmt = movie_repository.filtered(
        q, year, year_from, year_to, language, genre, status, hero_id, artist_id, role or "", director, music_director
    )
    stmt = apply_sort(stmt, sort, movie_repository.MOVIE_SORTS, "-release_year")
    return await movie_service.movies_out(db, await paginate(db, stmt, params, response))


@router.get("/{movie_id}", response_model=MovieDetailOut)
async def movie_page(movie_id: str, db: AsyncSession = Depends(get_db)):
    """Movie page: details, cast & crew, and songs."""
    return await movie_service.movie_detail(db, await _movie(db, movie_id))


@router.get("/{movie_id}/tracks", response_model=list[TrackOut])
async def movie_songs(movie_id: str, db: AsyncSession = Depends(get_db)):
    return await movie_service.movie_tracks(await _movie(db, movie_id))


# ================= Super Admin
@admin_router.post("", response_model=MovieDetailOut, status_code=201)
async def create_movie(body: MovieIn, admin: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    m = Movie(**body.model_dump(), created_by=admin.id)
    if m.release_year is None and isinstance(body.release_date, date):
        m.release_year = body.release_date.year
    m.cast, m.tracks = [], []
    db.add(m)
    await log_activity(db, admin.id, f'Added movie "{m.title}"')
    await db.commit()
    return await movie_service.movie_detail(db, m)


@admin_router.post("/import-saavn", response_model=MovieDetailOut, status_code=201)
async def import_movie(body: MovieImportIn, admin: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    """Create a movie (title, year, poster, music director, all songs) from its JioSaavn album."""
    try:
        m = await movie_service.import_from_saavn(
            db, body.album_id_or_url, admin.id, genre=body.genre, status=body.status, director_name=body.director_name
        )
    except saavn.SaavnError as e:
        raise NotFoundError(str(e))
    await log_activity(db, admin.id, f'Imported movie "{m.title}" from JioSaavn')
    await db.commit()
    return await movie_service.movie_detail(db, m)


@admin_router.patch("/{movie_id}", response_model=MovieDetailOut)
async def update_movie(movie_id: str, body: MovieUpdateIn, _: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    m = await _movie(db, movie_id)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(m, field, value)
    await db.commit()
    return await movie_service.movie_detail(db, m)


@admin_router.delete("/{movie_id}", status_code=204)
async def delete_movie(movie_id: str, admin: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    m = await _movie(db, movie_id)
    title = m.title
    await db.delete(m)
    await log_activity(db, admin.id, f'Deleted movie "{title}"')
    await db.commit()


@admin_router.post("/{movie_id}/cast", response_model=MovieDetailOut, status_code=201)
async def add_cast(movie_id: str, body: CastIn, _: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    """Add a hero, heroine, villain, director, music director, singer, lyricist..."""
    m = await _movie(db, movie_id)
    artist = await db.get(Artist, body.artist_id)
    if artist is None:
        raise NotFoundError("Artist not found")
    if any(c.artist_id == artist.id and c.role == body.role for c in m.cast):
        raise ConflictError("This person already has that role in the movie")
    await movie_service.add_cast(db, m, artist, body.role, body.character_name, body.position)
    await db.commit()
    return await movie_service.movie_detail(db, m)


@admin_router.delete("/{movie_id}/cast/{artist_id}", response_model=MovieDetailOut)
async def remove_cast(
    movie_id: str, artist_id: str, role: CastRole | None = None, _: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)
):
    """Remove a person (only the given ``role`` if sent)."""
    m = await _movie(db, movie_id)
    before = len(m.cast)
    m.cast = [c for c in m.cast if not (c.artist_id == artist_id and (role is None or c.role == role))]
    if len(m.cast) == before:
        raise NotFoundError("Cast member not found")
    for i, c in enumerate(m.cast):
        c.position = i
    await db.commit()
    return await movie_service.movie_detail(db, m)


@admin_router.post("/{movie_id}/tracks", response_model=MovieDetailOut, status_code=201)
async def add_track(movie_id: str, body: MovieTrackIn, _: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    """Link a song (Super Admin upload or JioSaavn song) to the movie."""
    m = await _movie(db, movie_id)
    if any(t.track_id == body.track_id for t in m.tracks):
        raise ConflictError("Song is already in this movie")
    snap = await resolve_track(db, body.track_id, body)
    movie_service.add_track(m, snap, body.position)
    await db.commit()
    return await movie_service.movie_detail(db, m)


@admin_router.delete("/{movie_id}/tracks/{track_id}", response_model=MovieDetailOut)
async def remove_track(movie_id: str, track_id: str, _: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    m = await _movie(db, movie_id)
    before = len(m.tracks)
    m.tracks = [t for t in m.tracks if t.track_id != track_id]
    if len(m.tracks) == before:
        raise NotFoundError("Song not in this movie")
    for i, t in enumerate(m.tracks):
        t.position = i
    await db.commit()
    return await movie_service.movie_detail(db, m)


@admin_router.put("/{movie_id}/tracks/order", response_model=MovieDetailOut)
async def reorder_tracks(movie_id: str, body: OrderIn, _: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    """``ids`` = track ids in soundtrack order."""
    m = await _movie(db, movie_id)
    order = {tid: i for i, tid in enumerate(body.ids)}
    m.tracks.sort(key=lambda t: order.get(t.track_id, len(order) + t.position))
    for i, t in enumerate(m.tracks):
        t.position = i
    await db.commit()
    return await movie_service.movie_detail(db, m)
