"""Artist categories (Music Director, Singer, Lyricist, Hero, Heroine,
Director...): browse artists by category, and Super Admin management."""

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.ext.asyncio import AsyncSession

from ..dependencies import catalog_admin, get_db
from ..exceptions import ConflictError, NotFoundError
from ..models import Artist, ArtistCategory, User
from ..repositories import movie_repository
from ..schemas import ArtistCategoriesIn, ArtistCategoryIn, ArtistCategoryOut, ArtistOut, MovieOut
from ..services import movies as movie_service
from ..utils.pagination import PageParams, apply_sort, page_params, paginate

router = APIRouter(prefix="/api/catalog", tags=["Artists & Categories"])
admin_router = APIRouter(prefix="/api/admin", tags=["Artists & Categories (Super Admin)"])


async def _category_out(db: AsyncSession, cats: list[ArtistCategory]) -> list[ArtistCategoryOut]:
    counts = await movie_repository.category_counts(db)
    out = []
    for c in cats:
        item = ArtistCategoryOut.model_validate(c)
        item.artist_count = counts.get(c.id, 0)
        out.append(item)
    return out


# ================= public
@router.get("/artist-categories", response_model=list[ArtistCategoryOut])
async def list_categories(db: AsyncSession = Depends(get_db)):
    return await _category_out(db, await movie_repository.categories(db))


@router.get("/people", response_model=list[ArtistOut])
async def list_people(
    response: Response,
    q: str = "",
    category: str = Query("", description="Category slug, e.g. music-director, singer, hero"),
    sort: str = Query("name", description="name, monthly_listeners, created_at; prefix - for descending"),
    params: PageParams = Depends(page_params),
    db: AsyncSession = Depends(get_db),
):
    """Artists with filters: name search and category."""
    stmt = apply_sort(movie_repository.artists_filtered(q, category), sort, movie_repository.ARTIST_SORTS, "name")
    return await movie_service.artists_out(db, await paginate(db, stmt, params, response))


@router.get("/heroes", response_model=list[ArtistOut])
async def list_heroes(response: Response, q: str = "", params: PageParams = Depends(page_params), db: AsyncSession = Depends(get_db)):
    """Shortcut for ``/people?category=hero``."""
    stmt = apply_sort(movie_repository.artists_filtered(q, "hero"), "name", movie_repository.ARTIST_SORTS, "name")
    return await movie_service.artists_out(db, await paginate(db, stmt, params, response))


@router.get("/people/{artist_id}/movies", response_model=list[MovieOut])
async def artist_movies(artist_id: str, role: str = "", db: AsyncSession = Depends(get_db)):
    """Movies an artist worked on (optionally only as ``role``), newest first."""
    stmt = apply_sort(movie_repository.filtered(artist_id=artist_id, role=role), "-release_year", movie_repository.MOVIE_SORTS, "-release_year")
    return await movie_service.movies_out(db, list((await db.execute(stmt)).scalars().all()))


# ================= Super Admin
@admin_router.post("/artist-categories", response_model=ArtistCategoryOut, status_code=201)
async def create_category(body: ArtistCategoryIn, _: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    slug = body.slug or movie_service.slugify(body.name)
    if await movie_repository.category_by_slug(db, slug):
        raise ConflictError("A category with this name already exists")
    c = ArtistCategory(name=body.name.strip(), slug=slug, description=body.description, sort_order=body.sort_order)
    db.add(c)
    await db.commit()
    return (await _category_out(db, [c]))[0]


@admin_router.put("/artist-categories/{category_id}", response_model=ArtistCategoryOut)
async def update_category(category_id: str, body: ArtistCategoryIn, _: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    c = await movie_repository.category(db, category_id)
    if c is None:
        raise NotFoundError("Category not found")
    slug = body.slug or c.slug
    other = await movie_repository.category_by_slug(db, slug)
    if other is not None and other.id != c.id:
        raise ConflictError("Another category already uses this slug")
    c.name, c.slug, c.description, c.sort_order = body.name.strip(), slug, body.description, body.sort_order
    await db.commit()
    return (await _category_out(db, [c]))[0]


@admin_router.delete("/artist-categories/{category_id}", status_code=204)
async def delete_category(category_id: str, _: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    c = await movie_repository.category(db, category_id)
    if c is None:
        raise NotFoundError("Category not found")
    await db.delete(c)
    await db.commit()


@admin_router.put("/artists/{artist_id}/categories", response_model=ArtistOut)
async def set_artist_categories(
    artist_id: str, body: ArtistCategoriesIn, _: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)
):
    """Replace an artist's categories (e.g. Music Director + Singer)."""
    artist = await db.get(Artist, artist_id)
    if artist is None:
        raise NotFoundError("Artist not found")
    await movie_service.set_categories(db, artist_id, body.category_ids)
    await db.commit()
    return (await movie_service.artists_out(db, [artist]))[0]
