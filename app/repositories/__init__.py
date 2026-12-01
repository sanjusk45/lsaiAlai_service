"""Database queries, grouped by table. Routers and services call these
instead of writing the same SELECTs in many places."""

from . import (
    movie_repository,
    playlist_repository,
    super_admin_repository,
    token_repository,
    track_repository,
    trending_repository,
    user_repository,
)

__all__ = [
    "movie_repository",
    "playlist_repository",
    "super_admin_repository",
    "token_repository",
    "track_repository",
    "trending_repository",
    "user_repository",
]
