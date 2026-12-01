"""Helpers shared by several routers."""

import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from ..exceptions import NotFoundError, UpstreamError
from ..models import ActivityLog, Playlist, Track, TrackSnapshot
from ..schemas import PlaylistOut, PlaylistSongOut, TrackOut, TrackRef
from . import saavn_engine as saavn

log = logging.getLogger(__name__)

DB_SOURCE = "Admin Supabase"


def track_to_out(t: Track) -> TrackOut:
    return TrackOut(
        id=t.id,
        title=t.title,
        artist=t.artist,
        album=t.album,
        genre=t.genre,
        duration_seconds=t.duration_seconds,
        cover_url=t.cover_url,
        audio_url=t.audio_url,
        has_lyrics=bool(t.lyrics),
        play_count=t.play_count,
        source=DB_SOURCE,
    )


def snapshot_to_out(s: TrackSnapshot) -> TrackOut:
    return TrackOut(
        id=s.track_id,
        title=s.title,
        artist=s.artist,
        album=s.album,
        duration_seconds=s.duration_seconds,
        cover_url=s.cover_url,
        audio_url=s.audio_url,
        source=s.source or ("JioSaavn" if s.track_id.startswith(saavn.SAAVN_PREFIX) else DB_SOURCE),
    )


async def resolve_track(db: AsyncSession, track_id: str, ref: TrackRef | None = None) -> dict[str, Any]:
    """Display fields for any track id, used to fill snapshot columns.

    Database tracks are read from the ``tracks`` table. JioSaavn songs use the
    fields the app sent (``ref``) and fall back to asking JioSaavn.
    """
    if track_id.startswith(saavn.SAAVN_PREFIX):
        if ref and ref.title:
            return {
                "track_id": track_id,
                "title": ref.title,
                "artist": ref.artist,
                "album": ref.album,
                "cover_url": ref.cover_url,
                "audio_url": ref.audio_url,
                "duration_seconds": ref.duration_seconds,
                "source": "JioSaavn",
            }
        try:
            t = await saavn.song(track_id)
        except saavn.SaavnError as e:
            raise UpstreamError(f"Could not load song from JioSaavn: {e}")
        if t is None:
            raise NotFoundError("Song not found")
        return {
            "track_id": track_id,
            "title": t.title,
            "artist": t.artist,
            "album": t.album,
            "cover_url": t.cover_url,
            "audio_url": t.audio_url,
            "duration_seconds": t.duration_seconds,
            "source": "JioSaavn",
        }

    track = await db.get(Track, track_id)
    if track is None:
        raise NotFoundError("Track not found")
    return {
        "track_id": track.id,
        "title": track.title,
        "artist": track.artist,
        "album": track.album,
        "cover_url": track.cover_url,
        "audio_url": track.audio_url,
        "duration_seconds": track.duration_seconds,
        "source": DB_SOURCE,
    }


def playlist_to_out(p: Playlist, with_songs: bool = True) -> PlaylistOut:
    songs = [PlaylistSongOut.model_validate(s) for s in p.songs] if with_songs else []
    return PlaylistOut(
        id=p.id,
        title=p.title,
        description=p.description,
        cover_url=p.cover_url or (p.songs[0].cover_url if p.songs else ""),
        is_official=p.is_official,
        is_featured=p.is_featured,
        owner_id=p.owner_id,
        song_count=len(p.songs),
        songs=songs,
    )


async def log_activity(db: AsyncSession, user_id: str, action: str) -> None:
    db.add(ActivityLog(user_id=user_id, action=action[:300]))
