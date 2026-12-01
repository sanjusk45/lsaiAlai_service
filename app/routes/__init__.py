"""All API routes in one place. Each module in ``app/routers`` owns one area;
this file decides which ones the app exposes and in what order."""

from fastapi import APIRouter

from ..routers import (
    admin,
    artist_categories,
    audio,
    auth,
    catalog,
    featured_playlists,
    health,
    library,
    movies,
    reports,
    saavn,
    super_admins,
    tracks,
    trending,
)

api_router = APIRouter()

api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(tracks.router)
api_router.include_router(saavn.router)
api_router.include_router(audio.router)
api_router.include_router(catalog.router)
api_router.include_router(artist_categories.router)
api_router.include_router(movies.router)
api_router.include_router(library.router)
api_router.include_router(reports.router)
api_router.include_router(trending.router)
# Before admin so /api/admin/<area>/... is matched by its own router first.
api_router.include_router(super_admins.router)
api_router.include_router(trending.admin_router)
api_router.include_router(featured_playlists.router)
api_router.include_router(movies.admin_router)
api_router.include_router(artist_categories.admin_router)
api_router.include_router(admin.router)

__all__ = ["api_router"]
