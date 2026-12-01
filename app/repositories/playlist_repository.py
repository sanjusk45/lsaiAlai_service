"""Queries on playlists, playlist_songs, featured_playlists and saved_playlists
(playlist songs and featured info are always loaded)."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..models import FeaturedPlaylist, Playlist, SavedPlaylist
from ..utils.time import utcnow


async def get_with_songs(db: AsyncSession, playlist_id: str) -> Playlist | None:
    return (
        await db.execute(select(Playlist).where(Playlist.id == playlist_id).options(selectinload(Playlist.songs)))
    ).scalar_one_or_none()


async def get_official(db: AsyncSession, playlist_id: str) -> Playlist | None:
    p = await get_with_songs(db, playlist_id)
    return p if p is not None and p.is_official else None


async def list_owned(db: AsyncSession, owner_id: str) -> list[Playlist]:
    stmt = select(Playlist).where(Playlist.owner_id == owner_id).options(selectinload(Playlist.songs)).order_by(Playlist.created_at)
    return list((await db.execute(stmt)).scalars().all())


async def list_official(db: AsyncSession) -> list[Playlist]:
    stmt = select(Playlist).where(Playlist.is_official).options(selectinload(Playlist.songs)).order_by(Playlist.created_at.desc())
    return list((await db.execute(stmt)).scalars().all())


# ---------------- featured_playlists
# Load the playlist, its songs and its own featured row (used by is_featured).
_FEATURED_LOAD = (
    selectinload(FeaturedPlaylist.playlist).selectinload(Playlist.songs),
    selectinload(FeaturedPlaylist.playlist).selectinload(Playlist.featured),
)


async def list_featured(db: AsyncSession, active_only: bool = True) -> list[FeaturedPlaylist]:
    """Featured rows in Home order, with their playlists and songs."""
    stmt = (
        select(FeaturedPlaylist)
        .options(*_FEATURED_LOAD)
        .order_by(FeaturedPlaylist.position, FeaturedPlaylist.created_at)
    )
    if active_only:
        now = utcnow()
        stmt = stmt.where(
            (FeaturedPlaylist.starts_at.is_(None) | (FeaturedPlaylist.starts_at <= now))
            & (FeaturedPlaylist.ends_at.is_(None) | (FeaturedPlaylist.ends_at > now))
        )
    return list((await db.execute(stmt)).scalars().all())


async def get_featured(db: AsyncSession, featured_id: str) -> FeaturedPlaylist | None:
    return (
        await db.execute(
            select(FeaturedPlaylist)
            .where(FeaturedPlaylist.id == featured_id)
            .options(*_FEATURED_LOAD)
        )
    ).scalar_one_or_none()


async def next_featured_position(db: AsyncSession) -> int:
    return (await db.scalar(select(func.max(FeaturedPlaylist.position))) or 0) + 1


# ---------------- saved_playlists
async def get_saved(db: AsyncSession, user_id: str, playlist_id: str) -> SavedPlaylist | None:
    return (
        await db.execute(select(SavedPlaylist).where(SavedPlaylist.user_id == user_id, SavedPlaylist.playlist_id == playlist_id))
    ).scalar_one_or_none()


async def list_saved(db: AsyncSession, user_id: str) -> list[Playlist]:
    stmt = (
        select(Playlist)
        .join(SavedPlaylist, SavedPlaylist.playlist_id == Playlist.id)
        .where(SavedPlaylist.user_id == user_id)
        .options(selectinload(Playlist.songs))
        .order_by(SavedPlaylist.created_at.desc())
    )
    return list((await db.execute(stmt)).scalars().all())
