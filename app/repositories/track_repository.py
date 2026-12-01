"""Queries on the tracks table."""

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import MovieTrack, Track


def matches(query: str):
    """WHERE clause: title, artist, album or genre contains ``query``."""
    like = f"%{query.strip()}%"
    return or_(Track.title.ilike(like), Track.artist.ilike(like), Track.album.ilike(like), Track.genre.ilike(like))


async def get(db: AsyncSession, track_id: str) -> Track | None:
    return await db.get(Track, track_id)


async def get_by_ids(db: AsyncSession, ids: list[str]) -> dict[str, Track]:
    if not ids:
        return {}
    rows = (await db.execute(select(Track).where(Track.id.in_(ids)))).scalars().all()
    return {t.id: t for t in rows}


async def most_played(db: AsyncSession, limit: int, only_played: bool = False) -> list[Track]:
    stmt = select(Track).order_by(Track.play_count.desc()).limit(limit)
    if only_played:
        stmt = stmt.where(Track.play_count > 0)
    return list((await db.execute(stmt)).scalars())


async def by_genre_names(db: AsyncSession, names: list[str], limit: int | None = None) -> list[Track]:
    stmt = select(Track).where(Track.genre.in_(names)).order_by(Track.play_count.desc())
    if limit:
        stmt = stmt.limit(limit)
    return list((await db.execute(stmt)).scalars())


# ---------------- filters (Catalog list, admin Catalog Manager)
TRACK_SORTS = {
    "created_at": Track.created_at,
    "play_count": Track.play_count,
    "title": Track.title,
    "artist": Track.artist,
    "duration": Track.duration_seconds,
}


def filtered(
    q: str = "",
    genre: str = "",
    artist: str = "",
    album: str = "",
    movie_id: str = "",
    min_duration: int | None = None,
    max_duration: int | None = None,
    uploaded_from=None,
    uploaded_to=None,
):
    """SELECT on tracks with every filter the catalog screens use."""
    stmt = select(Track)
    if q:
        stmt = stmt.where(matches(q))
    if genre:
        stmt = stmt.where(Track.genre == genre)
    if artist:
        stmt = stmt.where(Track.artist.ilike(f"%{artist}%"))
    if album:
        stmt = stmt.where(Track.album.ilike(f"%{album}%"))
    if movie_id:
        stmt = stmt.where(Track.id.in_(select(MovieTrack.track_id).where(MovieTrack.movie_id == movie_id)))
    if min_duration is not None:
        stmt = stmt.where(Track.duration_seconds >= min_duration)
    if max_duration is not None:
        stmt = stmt.where(Track.duration_seconds <= max_duration)
    if uploaded_from is not None:
        stmt = stmt.where(Track.created_at >= uploaded_from)
    if uploaded_to is not None:
        stmt = stmt.where(Track.created_at <= uploaded_to)
    return stmt
