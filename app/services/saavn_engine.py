"""JioSaavn through the native async ``saavnapi`` library (``from JioSaavn import ...``).

Every song is normalised to ``TrackOut`` (id ``saavn_<id>``, title, artist,
album, duration, cover_url = 500x500 image, audio_url = 320kbps media URL,
genre, source="JioSaavn"). HTML entities (&quot; &amp; &#039;) are unescaped.

saavnapi returns empty results on network errors instead of raising, so callers
just get fewer items when JioSaavn is unreachable.
"""

import asyncio
import html
import logging
import re
from typing import Any

from JioSaavn import (
    get_album,
    get_album_by_url,
    get_artist,
    get_lyrics,
    get_playlist,
    get_playlist_by_url,
    get_song,
    search,
    search_albums as _search_albums,
    search_artists as _search_artists,
    search_songs as _search_songs,
)

from ..schemas import TrackOut

log = logging.getLogger(__name__)

SAAVN_PREFIX = "saavn_"

# JioSaavn's permanent weekly Tamil chart playlists.
TAMIL_CHART_PLAYLISTS = [
    "https://www.jiosaavn.com/featured/tamil-top-songs/x7NaWNE3kRw_",
    "https://www.jiosaavn.com/featured/tamil-trending/Qh3xJvaftt0_",
]

# Music directors and singers shown on the Artists screen.
TAMIL_ARTISTS = [
    "Anirudh Ravichander",
    "A.R. Rahman",
    "Yuvan Shankar Raja",
    "Ilaiyaraaja",
    "Sai Abhyankkar",
    "G.V. Prakash",
    "Sid Sriram",
]

_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class SaavnError(Exception):
    """JioSaavn could not answer (bad id, not found, unreachable)."""


def strip_prefix(value: str) -> str:
    return value[len(SAAVN_PREFIX):] if value.startswith(SAAVN_PREFIX) else value


def _text(value: Any) -> str:
    return html.unescape(str(value or "")).strip()


def _seconds(duration: Any) -> int:
    """saavnapi gives "m:ss" strings; older payloads give seconds."""
    if duration is None or duration == "":
        return 0
    text = str(duration)
    try:
        if ":" in text:
            parts = [int(p) for p in text.split(":")]
            total = 0
            for p in parts:
                total = total * 60 + p
            return total
        return int(float(text))
    except ValueError:
        return 0


def _image_500(url: str) -> str:
    return (url or "").replace("150x150", "500x500").replace("50x50", "500x500")


def _audio_320(url: str | None) -> str:
    # saavnapi already returns the 320kbps file when JioSaavn has one.
    return url or ""


def to_track(song: dict[str, Any]) -> TrackOut:
    seconds = _seconds(song.get("duration"))
    language = _text(song.get("language"))
    album_id = song.get("album_id")
    music_id = song.get("music_id")
    artist_ids = [f"{SAAVN_PREFIX}{i.strip()}" for i in str(music_id or "").split(",") if i.strip()]
    return TrackOut(
        id=f"{SAAVN_PREFIX}{song.get('id', '')}",
        title=_text(song.get("title") or song.get("song") or song.get("name")),
        artist=_text(song.get("primary_artists") or song.get("all_artists") or song.get("music")),
        album=_text(song.get("album")),
        album_id=f"{SAAVN_PREFIX}{album_id}" if album_id else "",
        artist_ids=artist_ids,
        genre=language.title() if language else "",
        duration=seconds,
        duration_seconds=seconds,
        cover_url=_image_500(song.get("image") or ""),
        audio_url=_audio_320(song.get("media_url")),
        language=language,
        has_lyrics=bool(song.get("has_lyrics")),
        source="JioSaavn",
    )


def _tracks(songs: list[dict] | None) -> list[TrackOut]:
    return [to_track(s) for s in (songs or []) if isinstance(s, dict) and s.get("id")]


def _artist_card(a: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": f"{SAAVN_PREFIX}{a.get('id')}",
        "name": _text(a.get("name")),
        "photo_url": _image_500(a.get("image") or ""),
        "bio": "",
    }


def _album_card(a: dict[str, Any]) -> dict[str, Any]:
    year = str(a.get("year") or "")
    return {
        "id": f"{SAAVN_PREFIX}{a.get('id')}",
        "title": _text(a.get("name") or a.get("title")),
        "artist_name": _text(a.get("primary_artists")),
        "cover_url": _image_500(a.get("image") or ""),
        "release_year": int(year) if year.isdigit() else None,
        "label": _text(a.get("label")),
    }


# ---------------------------------------------------------------- songs
async def search_songs(query: str, page: int = 1, limit: int = 30) -> list[TrackOut]:
    """Song search with paging (page starts at 1)."""
    return _tracks(await _search_songs(query, limit=limit, page=max(1, page)))


async def quick_search(query: str, limit: int = 25) -> list[TrackOut]:
    """saavnapi ``search()`` (top results, no paging)."""
    return _tracks(await search(query, limit=limit))


async def song(song_id: str) -> TrackOut | None:
    raw = strip_prefix(song_id)
    if not _ID_RE.match(raw):
        raise SaavnError("Invalid song id")
    data = await get_song(raw)
    return to_track(data) if data else None


async def lyrics(song_id: str) -> str:
    raw = strip_prefix(song_id)
    if not _ID_RE.match(raw):
        raise SaavnError("Invalid song id")
    text = await get_lyrics(raw)
    if not text:
        raise SaavnError("Lyrics not available")
    return _text(text).replace("<br>", "\n").replace("<br/>", "\n")


# ---------------------------------------------------------------- albums / playlists
async def album(album_id_or_url: str) -> dict[str, Any]:
    """Full movie album with every track. Accepts an id, ``saavn_<id>`` or a jiosaavn.com album URL."""
    value = album_id_or_url.strip()
    if value.startswith("http"):
        data = await get_album_by_url(value)
    else:
        raw = strip_prefix(value)
        if not _ID_RE.match(raw):
            raise SaavnError("Invalid album id")
        data = await get_album(raw)
    if not data:
        raise SaavnError("Album not found")
    card = _album_card(data)
    songs = data.get("songs") or []
    if not card["artist_name"]:
        # Many movie albums leave primary_artists empty; every song names its music director.
        directors = [_text(s.get("music")) for s in songs if isinstance(s, dict) and s.get("music")]
        if directors:
            card["artist_name"] = max(set(directors), key=directors.count)
    tracks = _tracks(songs)
    return {**card, "song_count": len(tracks), "tracks": tracks}


async def playlist_songs(playlist_id_or_url: str, limit: int = 50) -> list[TrackOut]:
    value = playlist_id_or_url.strip()
    if value.startswith("http"):
        data = await get_playlist_by_url(value)
    else:
        raw = strip_prefix(value)
        if not _ID_RE.match(raw):
            raise SaavnError("Invalid playlist id")
        data = await get_playlist(raw)
    return _tracks((data or {}).get("songs"))[:limit]


async def tamil_charts(limit: int = 50) -> list[TrackOut]:
    """Both weekly Tamil charts, de-duplicated by song id."""
    results = await asyncio.gather(*(playlist_songs(u, limit) for u in TAMIL_CHART_PLAYLISTS), return_exceptions=True)
    seen: set[str] = set()
    out: list[TrackOut] = []
    for r in results:
        if isinstance(r, Exception):
            log.warning("Tamil chart failed: %s", r)
            continue
        for t in r:
            if t.id not in seen:
                seen.add(t.id)
                out.append(t)
    return out


# ---------------------------------------------------------------- artists
async def search_artists(query: str, limit: int = 10) -> list[dict[str, Any]]:
    return [_artist_card(a) for a in await _search_artists(query, limit=limit) if a.get("id")]


async def search_albums(query: str, limit: int = 10) -> list[dict[str, Any]]:
    return [_album_card(a) for a in await _search_albums(query, limit=limit) if a.get("id")]


async def artist_page(name_or_id: str, n_song: int = 30, n_album: int = 20) -> dict[str, Any]:
    """Songs and albums for a Tamil music director / singer, by name or id."""
    value = strip_prefix(name_or_id.strip())
    artist: dict[str, Any] | None = None
    if value.isdigit():
        artist = await get_artist(value, n_song=n_song, n_album=n_album)
    else:
        found = await _search_artists(value, limit=5)
        exact = next((a for a in found if _text(a.get("name")).lower() == value.lower()), None)
        pick = exact or (found[0] if found else None)
        if pick and str(pick.get("id", "")).isdigit():
            artist = await get_artist(str(pick["id"]), n_song=n_song, n_album=n_album)

    if artist:
        # Tamil first (artists like Anirudh also have Telugu/Hindi songs);
        # the sort is stable, so JioSaavn's order is kept within each group.
        songs = sorted(_tracks(artist.get("top_songs")), key=lambda t: (t.language or "").lower() != "tamil")
        raw_albums = sorted(
            (a for a in artist.get("top_albums") or [] if a.get("id")),
            key=lambda a: str(a.get("language") or "").lower() not in ("", "tamil"),
        )
        albums = [_album_card(a) for a in raw_albums]
        return {
            "id": f"{SAAVN_PREFIX}{artist.get('id')}",
            "name": _text(artist.get("name")) or value,
            "photo_url": _image_500(artist.get("image") or ""),
            "bio": _text(artist.get("bio")),
            "tracks": songs,
            "albums": albums,
        }

    # Not found as an artist page: fall back to searches.
    songs, albums = await asyncio.gather(search_songs(f"{value} Tamil", limit=n_song), search_albums(value, limit=n_album))
    return {"id": "", "name": value, "photo_url": "", "bio": "", "tracks": songs, "albums": albums}
