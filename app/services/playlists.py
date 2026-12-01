"""Featuring official playlists on Home (featured_playlists table)."""

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from ..models import FeaturedPlaylist, Playlist
from ..repositories import playlist_repository
from ..schemas import FeaturedPlaylistOut
from .common import playlist_to_out


async def feature(
    db: AsyncSession,
    playlist: Playlist,
    created_by: str | None,
    position: int | None = None,
    starts_at: datetime | None = None,
    ends_at: datetime | None = None,
) -> FeaturedPlaylist:
    """Pin an official playlist to Home (or update its slot). Caller commits."""
    if playlist.featured is None:
        playlist.featured = FeaturedPlaylist(
            created_by=created_by,
            position=position if position is not None else await playlist_repository.next_featured_position(db),
            starts_at=starts_at,
            ends_at=ends_at,
        )
    else:
        if position is not None:
            playlist.featured.position = position
        playlist.featured.starts_at = starts_at
        playlist.featured.ends_at = ends_at
    return playlist.featured


def unfeature(playlist: Playlist) -> None:
    playlist.featured = None  # delete-orphan removes the row


def featured_to_out(f: FeaturedPlaylist) -> FeaturedPlaylistOut:
    return FeaturedPlaylistOut(
        id=f.id,
        playlist_id=f.playlist_id,
        position=f.position,
        starts_at=f.starts_at,
        ends_at=f.ends_at,
        is_active=f.is_active(),
        playlist=playlist_to_out(f.playlist, with_songs=False),
    )
