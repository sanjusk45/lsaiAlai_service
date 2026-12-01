"""Every useful ``saavnapi`` function as an endpoint under /api/saavn.

Ids may be sent with or without the ``saavn_`` prefix. Home-style lists
(trending, charts, modules, featured, new releases) are cached for 10 minutes.
"""

from collections.abc import Awaitable
from typing import Any, Literal, TypeVar

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..dependencies import get_current_user, get_db
from ..exceptions import BadRequestError, NotFoundError
from ..models import LikedSong, PlayHistory, User
from ..repositories import playlist_repository
from ..schemas import (
    AlbumOut,
    ArtistOut,
    LyricsOut,
    MoodOut,
    SaavnAlbumOut,
    SaavnArtistFullOut,
    SaavnCategoriesOut,
    SaavnHomeOut,
    SaavnItemOut,
    SaavnPlaylistCardOut,
    SaavnPlaylistOut,
    SaavnSearchAllOut,
    TrackOut,
)
from ..services import saavn_engine as engine
from ..services import saavn_explore as explore
from ..services.common import snapshot_to_out

router = APIRouter(prefix="/api/saavn", tags=["JioSaavn (saavnapi)"])
T = TypeVar("T")


async def _run(coro: Awaitable[T]) -> T:
    """saavnapi problems -> 400 (bad input) or 404 (nothing found)."""
    try:
        return await coro
    except (engine.SaavnError, ValueError) as e:
        msg = str(e)
        if msg.startswith(("Invalid", "Unknown", "Artist id must")):
            raise BadRequestError(msg)
        raise NotFoundError(msg or "Not found on JioSaavn")


# ======================================================== search
@router.get("/search", response_model=SaavnSearchAllOut)
async def search_all(q: str = Query(..., min_length=1), limit: int = Query(5, ge=1, le=20)):
    """Songs, albums, artists and playlists in one call."""
    return await _run(explore.search_everything(q, limit))


@router.get("/search/songs", response_model=list[TrackOut])
async def search_songs(q: str = Query(..., min_length=1), page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=50)):
    return await _run(engine.search_songs(q, page=page, limit=limit))


@router.get("/search/albums", response_model=list[AlbumOut])
async def search_albums(q: str = Query(..., min_length=1), limit: int = Query(20, ge=1, le=50)):
    return [AlbumOut(**a) for a in await _run(engine.search_albums(q, limit=limit))]


@router.get("/search/artists", response_model=list[ArtistOut])
async def search_artists(q: str = Query(..., min_length=1), limit: int = Query(20, ge=1, le=50)):
    return [ArtistOut(**a) for a in await _run(engine.search_artists(q, limit=limit))]


@router.get("/search/playlists", response_model=list[SaavnPlaylistCardOut])
async def search_playlists(q: str = Query(..., min_length=1), page: int = Query(1, ge=1), limit: int = Query(20, ge=1, le=50)):
    return await _run(explore.search_playlists(q, page=page, limit=limit))


@router.get("/search/fuzzy", response_model=list[TrackOut])
async def search_fuzzy(q: str = Query(..., min_length=1), limit: int = Query(10, ge=1, le=50), min_score: float = Query(0.5, ge=0, le=1)):
    """Typo-tolerant song search ("anirudh hukm" still finds "Hukum")."""
    return await _run(explore.search_fuzzy(q, limit, min_score))


@router.get("/search/lyrics", response_model=list[TrackOut])
async def search_lyrics(snippet: str = Query(..., min_length=3), limit: int = Query(5, ge=1, le=20)):
    """Find songs by a lyric line (depends on JioSaavn lyrics being available)."""
    return await _run(explore.search_lyrics(snippet, limit))


@router.get("/search/top", response_model=list[str])
async def top_searches(limit: int = Query(10, ge=1, le=50)):
    """What people search most on JioSaavn right now."""
    return await _run(explore.top_searches(limit))


# ======================================================== songs
@router.get("/songs", response_model=list[TrackOut])
async def songs_batch(ids: str = Query(..., description="Comma-separated song ids (max 50)")):
    id_list = [i.strip() for i in ids.split(",") if i.strip()]
    if not id_list:
        raise BadRequestError("Send at least one id")
    return await _run(explore.songs_batch(id_list))


@router.get("/songs/by-url", response_model=TrackOut)
async def song_by_url(url: str = Query(..., pattern=r"^https://(www\.)?jiosaavn\.com/")):
    t = await _run(explore.song_by_url(url))
    if t is None:
        raise NotFoundError("Song not found")
    return t


@router.get("/songs/{song_id}", response_model=TrackOut)
async def song(song_id: str):
    t = await _run(engine.song(song_id))
    if t is None:
        raise NotFoundError("Song not found")
    return t


@router.get("/songs/{song_id}/lyrics", response_model=LyricsOut)
async def lyrics(song_id: str):
    text = await _run(engine.lyrics(song_id))
    return LyricsOut(track_id=f"{engine.SAAVN_PREFIX}{engine.strip_prefix(song_id)}", lyrics=text, source="JioSaavn")


@router.get("/songs/{song_id}/suggestions", response_model=list[TrackOut])
async def suggestions(song_id: str, limit: int = Query(10, ge=1, le=50)):
    """Songs like this one (JioSaavn recommendations)."""
    return await _run(explore.suggestions(song_id, limit))


@router.get("/songs/{song_id}/radio", response_model=list[TrackOut])
async def radio(song_id: str, limit: int = Query(20, ge=1, le=25)):
    """A radio station started from this song."""
    return await _run(explore.radio(song_id, limit))


@router.get("/songs/{song_id}/similar", response_model=list[TrackOut])
async def similar(song_id: str, hops: int = Query(2, ge=1, le=3), per_hop: int = Query(5, ge=1, le=10)):
    """Walks the similarity graph a few steps out from this song."""
    return await _run(explore.similar(song_id, hops, per_hop))


@router.get("/songs/{song_id}/queue", response_model=list[TrackOut])
async def smart_queue(song_id: str, size: int = Query(20, ge=1, le=50)):
    """Up Next queue that keeps flowing from this song (saavnapi SmartQueue)."""
    return await _run(explore.smart_queue(song_id, size))


@router.get("/songs/{song_id}/credits", response_model=dict[str, Any])
async def credits(song_id: str):
    """Singers, music, lyricists, starring, label, release date."""
    return await _run(explore.credits(song_id))


@router.get("/songs/{song_id}/mood", response_model=MoodOut)
async def mood(song_id: str):
    t = await _run(engine.song(song_id))
    if t is None:
        raise NotFoundError("Song not found")
    return MoodOut(track_id=t.id, title=t.title, mood=explore.mood_of(t))


# ======================================================== albums / playlists
@router.get("/albums/by-url", response_model=SaavnAlbumOut)
async def album_by_url(url: str = Query(..., pattern=r"^https://(www\.)?jiosaavn\.com/")):
    return SaavnAlbumOut(**await _run(explore.album_by_url(url)))


@router.get("/albums/{album_id}", response_model=SaavnAlbumOut)
async def album(album_id: str):
    return SaavnAlbumOut(**await _run(engine.album(album_id)))


@router.get("/playlists/by-url", response_model=SaavnPlaylistOut)
async def playlist_by_url(url: str = Query(..., pattern=r"^https://(www\.)?jiosaavn\.com/")):
    return await _run(explore.playlist(url))


@router.get("/playlists/{playlist_id}", response_model=SaavnPlaylistOut)
async def playlist(playlist_id: str):
    return await _run(explore.playlist(playlist_id))


# ======================================================== artists
@router.get("/artists/compare", response_model=dict[str, Any])
async def compare_artists(a: str, b: str):
    """Side-by-side followers, top songs/albums, language for two artist ids."""
    return await _run(explore.compare(a, b))


@router.get("/artists/{artist_id}", response_model=SaavnArtistFullOut)
async def artist(artist_id: str, n_song: int = Query(20, ge=1, le=50), n_album: int = Query(20, ge=1, le=50)):
    """Full artist page: bio, followers, top songs, albums, singles, similar artists."""
    return await _run(explore.artist_full(artist_id, n_song, n_album))


@router.get("/artists/{artist_id}/songs", response_model=list[TrackOut])
async def artist_songs(
    artist_id: str,
    page: int = Query(1, ge=1),
    category: Literal["popularity", "latest", "alphabetical"] = "popularity",
    sort_order: Literal["asc", "desc"] = "desc",
):
    return await _run(explore.artist_songs(artist_id, page, category, sort_order))


@router.get("/artists/{artist_id}/albums", response_model=list[AlbumOut])
async def artist_albums(
    artist_id: str,
    page: int = Query(1, ge=1),
    category: Literal["popularity", "latest", "alphabetical"] = "latest",
    sort_order: Literal["asc", "desc"] = "desc",
):
    return [AlbumOut(**a) for a in await _run(explore.artist_albums(artist_id, page, category, sort_order))]


@router.get("/artists/{artist_id}/radio", response_model=list[TrackOut])
async def artist_radio(artist_id: str, size: int = Query(30, ge=1, le=50)):
    """Artist radio: their top songs followed by similar songs."""
    return await _run(explore.artist_radio_tracks(artist_id, size))


# ======================================================== home / discover
@router.get("/home", response_model=SaavnHomeOut)
async def home(language: str = "tamil", limit: int = Query(10, ge=1, le=50)):
    """All JioSaavn home modules: trending, new releases, charts, featured playlists."""
    return await _run(explore.home_modules(language, limit))


@router.get("/trending", response_model=list[SaavnItemOut])
async def trending(language: str = "tamil", limit: int = Query(20, ge=1, le=50)):
    return await _run(explore.trending(language, limit))


@router.get("/new-releases", response_model=list[SaavnItemOut])
async def new_releases(language: str = "tamil", limit: int = Query(20, ge=1, le=50)):
    """Newest albums on JioSaavn (``language=""`` for all languages)."""
    return await _run(explore.new_releases(language, limit))


@router.get("/release-calendar", response_model=list[SaavnItemOut])
async def release_calendar(language: str = "tamil"):
    """New releases sorted by release date, newest first."""
    return await _run(explore.release_calendar(language))


@router.get("/charts", response_model=list[SaavnPlaylistCardOut])
async def charts(language: str = "", limit: int = Query(20, ge=1, le=50)):
    """JioSaavn charts; pass ``language`` for regional charts."""
    return await _run(explore.charts_for_language(language, limit) if language else explore.charts(limit))


@router.get("/featured-playlists", response_model=list[SaavnPlaylistCardOut])
async def featured(language: str = "tamil", limit: int = Query(20, ge=1, le=50)):
    return await _run(explore.featured_playlists(language, limit))


@router.get("/browse", response_model=SaavnCategoriesOut)
async def browse_categories():
    """Languages, moods and genres you can browse."""
    return explore.categories()


@router.get("/browse/{kind}/{value}", response_model=list[TrackOut])
async def browse(kind: Literal["language", "mood", "genre"], value: str, limit: int = Query(20, ge=1, le=50)):
    """Top songs for a language (tamil), mood (romantic, party, workout...) or genre."""
    return await _run(explore.browse(kind, value, limit))


@router.get("/years/{year}", response_model=list[TrackOut])
async def time_machine(year: int, limit: int = Query(30, ge=1, le=50)):
    """Songs from a given year (time machine)."""
    if not 1931 <= year <= 2100:
        raise BadRequestError("Year must be between 1931 and 2100")
    return await _run(explore.songs_of_year(year, limit))


# ======================================================== for the signed-in user
async def _history_ids(db: AsyncSession, user: User, limit: int = 50) -> list[str]:
    rows = (
        await db.execute(select(PlayHistory.track_id).where(PlayHistory.user_id == user.id).order_by(PlayHistory.played_at.desc()).limit(limit))
    ).scalars()
    liked = (await db.execute(select(LikedSong.track_id).where(LikedSong.user_id == user.id).limit(limit))).scalars()
    return list(dict.fromkeys([*rows, *liked]))


@router.get("/me/daily-mix", response_model=list[TrackOut])
async def my_daily_mix(size: int = Query(30, ge=1, le=50), user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """A mix that changes every day, seeded from the user's JioSaavn plays and likes."""
    return await _run(explore.mix_for(await _history_ids(db, user), size))


@router.get("/me/recommendations", response_model=list[TrackOut])
async def my_recommendations(limit: int = Query(20, ge=1, le=50), user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Songs suggested from the user's recent JioSaavn listening."""
    return await _run(explore.recommendations_for(await _history_ids(db, user), limit))


@router.get("/me/insights", response_model=dict[str, Any])
async def my_insights(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Listening stats: top artists, moods, durations... from play history."""
    rows = (
        await db.execute(select(PlayHistory).where(PlayHistory.user_id == user.id).order_by(PlayHistory.played_at.desc()).limit(500))
    ).scalars()
    return explore.insights_for([snapshot_to_out(r) for r in rows])


@router.get("/analyze/playlists/{playlist_id}", response_model=dict[str, Any])
async def analyze_playlist(playlist_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Stats, duplicate songs and mood mix of one of your playlists (or an official one)."""
    p = await playlist_repository.get_with_songs(db, playlist_id)
    if p is None or not (p.is_official or p.owner_id == user.id):
        raise NotFoundError("Playlist not found")
    return explore.analyze([snapshot_to_out(s) for s in p.songs])
