"""Queries on movies, movie_cast, movie_tracks, artist_categories and their links."""

from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Artist, ArtistCategory, ArtistCategoryLink, Movie, MovieCast

MOVIE_SORTS = {
    "release_year": Movie.release_year,
    "release_date": Movie.release_date,
    "title": Movie.title,
    "created_at": Movie.created_at,
}

ARTIST_SORTS = {
    "name": Artist.name,
    "monthly_listeners": Artist.monthly_listeners,
    "created_at": Artist.created_at,
}


async def get(db: AsyncSession, movie_id: str) -> Movie | None:
    return await db.get(Movie, movie_id)


def filtered(
    q: str = "",
    year: int | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    language: str = "",
    genre: str = "",
    status: str = "",
    hero_id: str = "",
    artist_id: str = "",
    role: str = "",
    director: str = "",
    music_director: str = "",
) -> Select:
    stmt = select(Movie)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Movie.title.ilike(like), Movie.director_name.ilike(like), Movie.music_director_name.ilike(like)))
    if year is not None:
        stmt = stmt.where(Movie.release_year == year)
    if year_from is not None:
        stmt = stmt.where(Movie.release_year >= year_from)
    if year_to is not None:
        stmt = stmt.where(Movie.release_year <= year_to)
    if language:
        stmt = stmt.where(func.lower(Movie.language) == language.lower())
    if genre:
        stmt = stmt.where(Movie.genre.ilike(f"%{genre}%"))
    if status:
        stmt = stmt.where(Movie.status == status)
    if hero_id:
        stmt = stmt.where(Movie.id.in_(select(MovieCast.movie_id).where(MovieCast.artist_id == hero_id, MovieCast.role == "hero")))
    if artist_id:
        cast = select(MovieCast.movie_id).where(MovieCast.artist_id == artist_id)
        if role:
            cast = cast.where(MovieCast.role == role)
        stmt = stmt.where(Movie.id.in_(cast))
    if director:
        stmt = stmt.where(Movie.director_name.ilike(f"%{director}%"))
    if music_director:
        stmt = stmt.where(Movie.music_director_name.ilike(f"%{music_director}%"))
    return stmt


async def artists_by_ids(db: AsyncSession, ids: list[str]) -> dict[str, Artist]:
    if not ids:
        return {}
    return {a.id: a for a in (await db.execute(select(Artist).where(Artist.id.in_(ids)))).scalars()}


# ---------------- categories
async def categories(db: AsyncSession) -> list[ArtistCategory]:
    return list((await db.execute(select(ArtistCategory).order_by(ArtistCategory.sort_order, ArtistCategory.name))).scalars())


async def category(db: AsyncSession, category_id: str) -> ArtistCategory | None:
    return await db.get(ArtistCategory, category_id)


async def category_by_slug(db: AsyncSession, slug: str) -> ArtistCategory | None:
    return (await db.execute(select(ArtistCategory).where(ArtistCategory.slug == slug))).scalar_one_or_none()


async def category_counts(db: AsyncSession) -> dict[str, int]:
    rows = (
        await db.execute(select(ArtistCategoryLink.category_id, func.count()).group_by(ArtistCategoryLink.category_id))
    ).all()
    return {cid: n for cid, n in rows}


async def slugs_for_artists(db: AsyncSession, artist_ids: list[str]) -> dict[str, list[str]]:
    if not artist_ids:
        return {}
    rows = (
        await db.execute(
            select(ArtistCategoryLink.artist_id, ArtistCategory.slug)
            .join(ArtistCategory, ArtistCategory.id == ArtistCategoryLink.category_id)
            .where(ArtistCategoryLink.artist_id.in_(artist_ids))
            .order_by(ArtistCategory.sort_order)
        )
    ).all()
    out: dict[str, list[str]] = {}
    for aid, slug in rows:
        out.setdefault(aid, []).append(slug)
    return out


def artists_filtered(q: str = "", category_slug: str = "") -> Select:
    stmt = select(Artist)
    if q:
        stmt = stmt.where(Artist.name.ilike(f"%{q.strip()}%"))
    if category_slug:
        stmt = stmt.where(
            Artist.id.in_(
                select(ArtistCategoryLink.artist_id)
                .join(ArtistCategory, ArtistCategory.id == ArtistCategoryLink.category_id)
                .where(ArtistCategory.slug == category_slug)
            )
        )
    return stmt
