"""Hybrid Tamil catalog: Super Admin tracks (PostgreSQL) + live JioSaavn songs
through the native ``saavnapi`` library. Used by Home, Search, Artist/Album
pages, Lyrics and the player."""

import asyncio
import logging
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Body, Depends, Query, Response
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..dependencies import get_current_user, get_db
from ..exceptions import BadRequestError, NotFoundError
from ..models import Album, Artist, PlayHistory, Track, User
from ..repositories import track_repository
from ..schemas import (
    AlbumOut,
    ArtistOut,
    LyricsOut,
    SaavnAlbumOut,
    SaavnArtistPageOut,
    SearchOut,
    TrackOut,
    TrackPage,
    TrackRef,
)
from ..services import saavn_engine as saavn
from ..services import trending as trending_service
from ..services.common import log_activity, resolve_track, snapshot_to_out, track_to_out
from ..utils.pagination import PageParams, apply_sort, page_params, paginate
from ..utils.time import utcnow

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/tracks", tags=["Tracks"])

DEFAULT_QUERY = "Tamil Hits"


@router.get("", response_model=list[TrackOut])
async def list_tracks(
    response: Response,
    q: str = "",
    genre: str = "",
    artist: str = "",
    album: str = "",
    movie_id: str = "",
    min_duration: int | None = Query(None, ge=0, description="seconds"),
    max_duration: int | None = Query(None, ge=0, description="seconds"),
    uploaded_from: datetime | None = None,
    uploaded_to: datetime | None = None,
    sort: str = Query("-created_at", description="created_at, play_count, title, artist, duration; prefix - for descending"),
    params: PageParams = Depends(page_params),
    db: AsyncSession = Depends(get_db),
):
    """Super Admin tracks with filters (total in ``X-Total-Count``)."""
    stmt = track_repository.filtered(q, genre, artist, album, movie_id, min_duration, max_duration, uploaded_from, uploaded_to)
    stmt = apply_sort(stmt, sort, track_repository.TRACK_SORTS, "-created_at")
    return [track_to_out(t) for t in await paginate(db, stmt, params, response)]


@router.get("/tamil-feed", response_model=TrackPage)
async def tamil_feed(
    query: str = DEFAULT_QUERY,
    page: int = Query(1, ge=1),
    limit: int = Query(30, ge=1, le=50),
    source: Literal["all", "admin", "jiosaavn"] = "all",
    db: AsyncSession = Depends(get_db),
):
    """Page 1 starts with matching Super Admin tracks (``source="Admin Supabase"``),
    followed by JioSaavn results for ``"{query} Tamil"``."""
    items: list[TrackOut] = []
    if page == 1 and source in ("all", "admin"):
        stmt = select(Track).order_by(Track.created_at.desc()).limit(50)
        if query.strip() and query != DEFAULT_QUERY:
            stmt = stmt.where(track_repository.matches(query))
        items.extend(track_to_out(t) for t in (await db.execute(stmt)).scalars())
    remote: list[TrackOut] = []
    if source in ("all", "jiosaavn"):
        remote = await saavn.search_songs(f"{query} Tamil", page=page, limit=limit)
        items.extend(remote)
    return TrackPage(items=items, page=page, limit=limit, has_more=len(remote) >= limit)


@router.get("/new-releases", response_model=list[TrackOut])
async def new_releases(limit: int = Query(50, ge=1, le=100)):
    """JioSaavn's weekly Tamil charts (de-duplicated), falling back to a
    "New Tamil Songs" search when the charts are empty."""
    tracks = await saavn.tamil_charts(limit)
    if not tracks:
        tracks = await saavn.quick_search("New Tamil Songs", limit=25)
    return tracks[:limit]


@router.get("/trending", response_model=list[TrackOut])
async def trending(limit: int = Query(20, ge=1, le=60), db: AsyncSession = Depends(get_db)):
    """Home → Trending Now: our trending chart (see /api/trending), then JioSaavn's Tamil chart."""
    items = [snapshot_to_out(r) for r in await trending_service.chart(db, limit=limit)]
    if not items:
        items = [track_to_out(t) for t in await track_repository.most_played(db, 5, only_played=True)]
    seen = {t.id for t in items}
    items.extend(t for t in await saavn.playlist_songs(saavn.TAMIL_CHART_PLAYLISTS[1], limit=limit) if t.id not in seen)
    return items[:limit]


@router.get("/search", response_model=SearchOut)
async def search(
    q: str = Query(..., min_length=1),
    type: Literal["all", "songs", "artists", "albums"] = "all",
    source: Literal["all", "admin", "jiosaavn"] = "all",
    limit: int = Query(20, ge=1, le=50),
    db: AsyncSession = Depends(get_db),
):
    """Search screen: songs, artists and albums from the database and JioSaavn.
    Filter with ``type`` and ``source``."""
    like = f"%{q.strip()}%"
    want = lambda kind: type in ("all", kind)  # noqa: E731
    local = source in ("all", "admin")
    remote = source in ("all", "jiosaavn")

    db_tracks = (await db.execute(select(Track).where(track_repository.matches(q)).limit(limit))).scalars().all() if local and want("songs") else []
    db_artists = (await db.execute(select(Artist).where(Artist.name.ilike(like)).limit(10))).scalars().all() if local and want("artists") else []
    db_albums = (
        (await db.execute(select(Album).where(or_(Album.title.ilike(like), Album.artist_name.ilike(like))).limit(10))).scalars().all()
        if local and want("albums")
        else []
    )

    async def nothing():
        return []

    songs_r, artists_r, albums_r = await asyncio.gather(
        saavn.search_songs(q, limit=limit) if remote and want("songs") else nothing(),
        saavn.search_artists(q) if remote and want("artists") else nothing(),
        saavn.search_albums(q) if remote and want("albums") else nothing(),
        return_exceptions=True,
    )
    ok = lambda r: [] if isinstance(r, Exception) else r  # noqa: E731
    songs, saavn_albums = ok(songs_r), ok(albums_r)
    # JioSaavn album search leaves the artist empty; take it from a song of
    # the same album when the song search found one.
    artist_by_album = {t.album_id: t.artist for t in songs if t.album_id and t.artist}
    for a in saavn_albums:
        if not a.get("artist_name"):
            a["artist_name"] = artist_by_album.get(a.get("id"), "")
    return SearchOut(
        query=q,
        tracks=[track_to_out(t) for t in db_tracks] + songs,
        artists=[ArtistOut.model_validate(a) for a in db_artists] + [ArtistOut(**a) for a in ok(artists_r)],
        albums=[AlbumOut.model_validate(a) for a in db_albums] + [AlbumOut(**a) for a in saavn_albums],
    )


@router.get("/artists", response_model=list[str])
async def tamil_artists():
    """Tamil music directors and singers for the Artists screen."""
    return saavn.TAMIL_ARTISTS


@router.get("/artists/{artist_name}", response_model=SaavnArtistPageOut)
async def artist_songs_and_albums(artist_name: str, limit: int = Query(30, ge=1, le=50)):
    """Songs and albums of a music director / singer, by name (e.g. "Anirudh
    Ravichander") or JioSaavn id (``saavn_455663``)."""
    try:
        page = await saavn.artist_page(artist_name, n_song=limit)
    except saavn.SaavnError as e:
        raise NotFoundError(str(e))
    return SaavnArtistPageOut(**page)


@router.get("/albums/{album_id_or_url:path}", response_model=SaavnAlbumOut)
async def album_tracklist(album_id_or_url: str):
    """Full movie album (e.g. Leo, Jailer, Coolie, Vidaamuyarchi, Amaran) by
    JioSaavn id, ``saavn_<id>`` or jiosaavn.com album URL."""
    try:
        data = await saavn.album(album_id_or_url)
    except saavn.SaavnError as e:
        raise NotFoundError(str(e))
    return SaavnAlbumOut(**data)


@router.get("/{song_id}/lyrics", response_model=LyricsOut)
async def lyrics(song_id: str, db: AsyncSession = Depends(get_db)):
    """JioSaavn lyrics (``saavn_`` prefix is stripped) or Super Admin lyrics."""
    if song_id.startswith(saavn.SAAVN_PREFIX):
        try:
            text = await saavn.lyrics(song_id)
        except saavn.SaavnError:
            raise NotFoundError("Lyrics are not available for this song")
        return LyricsOut(track_id=song_id, lyrics=text, source="JioSaavn")
    track = await db.get(Track, song_id)
    if track is None:
        raise NotFoundError("Track not found")
    if not track.lyrics:
        raise NotFoundError("Lyrics are not available for this song")
    return LyricsOut(track_id=song_id, lyrics=track.lyrics, source="Admin Supabase")


@router.get("/{track_id}", response_model=TrackOut)
async def get_track(track_id: str, db: AsyncSession = Depends(get_db)):
    if track_id.startswith(saavn.SAAVN_PREFIX):
        try:
            t = await saavn.song(track_id)
        except saavn.SaavnError as e:
            raise BadRequestError(str(e))
        if t is None:
            raise NotFoundError("Song not found")
        return t
    track = await db.get(Track, track_id)
    if track is None:
        raise NotFoundError("Track not found")
    return track_to_out(track)


@router.post("/{track_id}/play", status_code=204)
async def record_play(
    track_id: str,
    ref: TrackRef | None = Body(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Call when a song starts: feeds Recently Played, stream counts and Trending."""
    snap = await resolve_track(db, track_id, ref)
    if not track_id.startswith(saavn.SAAVN_PREFIX):
        track = await db.get(Track, track_id)
        if track:
            track.play_count += 1
    db.add(PlayHistory(user_id=user.id, **snap))
    user.last_active_at = utcnow()
    await log_activity(db, user.id, f'Played "{snap["title"]}"')
    await db.commit()
