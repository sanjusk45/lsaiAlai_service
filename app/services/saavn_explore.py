"""The rest of the ``saavnapi`` library: full search, song radio /
suggestions / credits, artist pages, home modules, charts, browse, discovery
and analysis. Everything is normalised the same way as ``saavn_engine``."""

from typing import Any

from JioSaavn import (
    Insights,
    SmartQueue,
    analyze_playlist,
    find_duplicates,
    fuzzy_search,
    get_album_by_url,
    get_artist,
    get_artist_top_albums,
    get_artist_top_songs,
    get_charts,
    get_featured_playlists,
    get_modules,
    get_new_releases,
    get_playlist,
    get_playlist_by_url,
    get_radio,
    get_song_by_url,
    get_songs,
    get_suggestions,
    get_top_searches,
    get_trending,
    infer_mood,
    recommend_from_history,
    search_all as _search_all,
    search_by_lyrics,
    search_playlists as _search_playlists,
    similar_songs_deep,
)
from JioSaavn.Modules.Browse import GENRES, LANGUAGES, MOODS, browse_genre, browse_language, browse_mood
from JioSaavn.Modules.Discovery import artist_radio, daily_mix, regional_charts, time_machine
from JioSaavn.Modules.Social import compare_artists, get_release_calendar, get_song_credits

from ..schemas import TrackOut
from ..utils.cache import cached
from .saavn_engine import (
    SAAVN_PREFIX,
    SaavnError,
    _album_card,
    _artist_card,
    _ID_RE,
    _image_500,
    _text,
    _tracks,
    strip_prefix,
    to_track,
)

HOME_TTL = 600  # launch-data based endpoints are cached for 10 minutes


def _raw_id(value: str, what: str = "id") -> str:
    raw = strip_prefix(value.strip())
    if not _ID_RE.match(raw):
        raise SaavnError(f"Invalid {what}")
    return raw


def _playlist_card(p: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": f"{SAAVN_PREFIX}{p.get('id')}",
        "title": _text(p.get("name") or p.get("title") or p.get("listname")),
        "cover_url": _image_500(p.get("image") or ""),
        "song_count": _int(p.get("song_count")),
        "follower_count": _int(p.get("follower_count")),
        "language": _text(p.get("language")),
        "url": p.get("perma_url") or "",
    }


def _item_card(i: dict[str, Any]) -> dict[str, Any]:
    """Mixed home items (song / album / playlist)."""
    year = str(i.get("year") or "")
    return {
        "id": f"{SAAVN_PREFIX}{i.get('id')}",
        "type": i.get("type") or "",
        "title": _text(i.get("title") or i.get("name")),
        "subtitle": _text(i.get("primary_artists")),
        "cover_url": _image_500(i.get("image") or ""),
        "language": _text(i.get("language")),
        "year": int(year) if year.isdigit() else None,
        "release_date": i.get("release_date") or "",
        "song_count": _int(i.get("song_count")),
        "url": i.get("perma_url") or "",
    }


def _int(v: Any) -> int | None:
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def _song_dict(t: TrackOut) -> dict[str, Any]:
    """Our track in saavnapi's song shape, for its analysis helpers."""
    return {
        "id": strip_prefix(t.id),
        "name": t.title,
        "title": t.title,
        "primary_artists": t.artist,
        "album": t.album,
        "duration": t.duration_seconds,
        "language": t.language or ("tamil" if t.source == "Admin Supabase" else ""),
    }


# ======================================================== search
async def search_everything(q: str, limit: int = 5) -> dict[str, Any]:
    data = await _search_all(q, limit=limit)
    return {
        "songs": _tracks(data.get("songs")),
        "albums": [_album_card(a) for a in data.get("albums") or [] if a.get("id")],
        "artists": [_artist_card(a) for a in data.get("artists") or [] if a.get("id")],
        "playlists": [_playlist_card(p) for p in data.get("playlists") or [] if p.get("id")],
    }


async def search_playlists(q: str, page: int = 1, limit: int = 20) -> list[dict]:
    return [_playlist_card(p) for p in await _search_playlists(q, limit=limit, page=page) if p.get("id")]


async def search_fuzzy(q: str, limit: int = 10, min_score: float = 0.5) -> list[TrackOut]:
    return _tracks(await fuzzy_search(q, limit=limit, min_score=min_score))


async def search_lyrics(snippet: str, limit: int = 5) -> list[TrackOut]:
    return _tracks(await search_by_lyrics(snippet, limit=limit))


async def top_searches(limit: int = 10) -> list[str]:
    return await cached(f"top_searches:{limit}", HOME_TTL, lambda: get_top_searches(limit=limit))


# ======================================================== songs
async def songs_batch(ids: list[str]) -> list[TrackOut]:
    raw = [_raw_id(i, "song id") for i in ids][:50]
    return _tracks(await get_songs(raw))


async def song_by_url(url: str) -> TrackOut | None:
    data = await get_song_by_url(url)
    return to_track(data) if data else None


async def suggestions(song_id: str, limit: int = 10) -> list[TrackOut]:
    return _tracks(await get_suggestions(_raw_id(song_id, "song id"), limit=limit))


async def radio(song_id: str, limit: int = 20) -> list[TrackOut]:
    return _tracks(await get_radio(_raw_id(song_id, "song id"), limit=limit))


async def similar(song_id: str, hops: int = 2, per_hop: int = 5) -> list[TrackOut]:
    return _tracks(await similar_songs_deep(_raw_id(song_id, "song id"), hops=hops, per_hop=per_hop))


async def credits(song_id: str) -> dict[str, Any]:
    data = await get_song_credits(_raw_id(song_id, "song id"))
    if not data:
        raise SaavnError("Song not found")
    return {k: (_text(v) if isinstance(v, str) else v) for k, v in data.items()}


async def smart_queue(song_id: str, size: int = 20) -> list[TrackOut]:
    queue = SmartQueue(seed_song_id=_raw_id(song_id, "song id"), target_size=size)
    return _tracks(await queue.peek(size))


def mood_of(track: TrackOut) -> str:
    return infer_mood(_song_dict(track))


# ======================================================== albums / playlists by URL or id
async def album_by_url(url: str) -> dict[str, Any]:
    data = await get_album_by_url(url)
    if not data:
        raise SaavnError("Album not found")
    return {**_album_card(data), "song_count": len(data.get("songs") or []), "tracks": _tracks(data.get("songs"))}


async def playlist(playlist_id_or_url: str) -> dict[str, Any]:
    value = playlist_id_or_url.strip()
    data = await (get_playlist_by_url(value) if value.startswith("http") else get_playlist(_raw_id(value, "playlist id")))
    if not data:
        raise SaavnError("Playlist not found")
    tracks = _tracks(data.get("songs"))
    return {**_playlist_card(data), "song_count": len(tracks), "tracks": tracks}


# ======================================================== artists
def _artist_full(a: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": f"{SAAVN_PREFIX}{a.get('id')}",
        "name": _text(a.get("name")),
        "photo_url": _image_500(a.get("image") or ""),
        "bio": _text(a.get("bio")),
        "follower_count": _int(a.get("follower_count")),
        "fan_count": _int(a.get("fan_count")),
        "is_verified": bool(a.get("is_verified")),
        "dominant_language": _text(a.get("dominant_language")),
        "dominant_type": _text(a.get("dominant_type")),
        "dob": a.get("dob") or "",
        "wiki": a.get("wiki") or "",
        "top_songs": _tracks(a.get("top_songs")),
        "top_albums": [_album_card(x) for x in a.get("top_albums") or [] if x.get("id")],
        "singles": _tracks(a.get("singles")),
        "similar_artists": [_artist_card(x) for x in a.get("similar_artists") or [] if x.get("id")],
    }


async def artist_full(artist_id: str, n_song: int = 20, n_album: int = 20) -> dict[str, Any]:
    raw = _raw_id(artist_id, "artist id")
    if not raw.isdigit():
        raise SaavnError("Artist id must be numeric (use /api/saavn/search/artists to find it)")
    data = await get_artist(raw, n_song=n_song, n_album=n_album)
    if not data:
        raise SaavnError("Artist not found")
    return _artist_full(data)


async def artist_songs(artist_id: str, page: int = 1, category: str = "popularity", sort_order: str = "desc") -> list[TrackOut]:
    return _tracks(await get_artist_top_songs(_raw_id(artist_id, "artist id"), page=page, category=category, sort_order=sort_order))


async def artist_albums(artist_id: str, page: int = 1, category: str = "latest", sort_order: str = "desc") -> list[dict]:
    rows = await get_artist_top_albums(_raw_id(artist_id, "artist id"), page=page, category=category, sort_order=sort_order)
    return [_album_card(a) for a in rows if a.get("id")]


async def artist_radio_tracks(artist_id: str, size: int = 30) -> list[TrackOut]:
    return _tracks(await artist_radio(_raw_id(artist_id, "artist id"), size=size))


async def compare(artist_a: str, artist_b: str) -> dict[str, Any]:
    return await compare_artists(_raw_id(artist_a, "artist id"), _raw_id(artist_b, "artist id"))


# ======================================================== home / discover (cached)
def _lang(language: str | None) -> str:
    return (language or "").strip().lower()


async def trending(language: str | None = "tamil", limit: int = 20) -> list[dict]:
    lang = _lang(language) or None
    rows = await cached(f"trending:{lang}:{limit}", HOME_TTL, lambda: get_trending(language=lang, limit=limit))
    return [_item_card(i) for i in rows or [] if i.get("id")]


async def new_releases(language: str | None = "tamil", limit: int = 20) -> list[dict]:
    lang = _lang(language) or None
    rows = await cached(f"new_releases:{lang}:{limit}", HOME_TTL, lambda: get_new_releases(language=lang, limit=limit))
    return [_item_card(i) for i in rows or [] if i.get("id")]


async def charts(limit: int = 20) -> list[dict]:
    rows = await cached(f"charts:{limit}", HOME_TTL, lambda: get_charts(limit=limit))
    return [_playlist_card(p) for p in rows or [] if p.get("id")]


async def charts_for_language(language: str, limit: int = 20) -> list[dict]:
    rows = await cached(f"regional:{_lang(language)}:{limit}", HOME_TTL, lambda: regional_charts(_lang(language), limit=limit))
    return [_playlist_card(p) for p in rows or [] if p.get("id")]


async def featured_playlists(language: str | None = "tamil", limit: int = 20) -> list[dict]:
    lang = _lang(language) or None
    rows = await cached(f"featured:{lang}:{limit}", HOME_TTL, lambda: get_featured_playlists(language=lang, limit=limit))
    return [_playlist_card(p) for p in rows or [] if p.get("id")]


async def home_modules(language: str | None = "tamil", limit: int = 10) -> dict[str, list[dict]]:
    lang = _lang(language) or None
    data = await cached(f"modules:{lang}:{limit}", HOME_TTL, lambda: get_modules(language=lang, limit=limit)) or {}
    return {
        "trending": [_item_card(i) for i in data.get("trending") or [] if i.get("id")],
        "new_releases": [_item_card(i) for i in data.get("new_releases") or [] if i.get("id")],
        "charts": [_playlist_card(p) for p in data.get("charts") or [] if p.get("id")],
        "featured_playlists": [_playlist_card(p) for p in data.get("featured_playlists") or [] if p.get("id")],
    }


async def release_calendar(language: str | None = "tamil") -> list[dict]:
    rows = await cached("release_calendar", HOME_TTL, lambda: get_release_calendar())
    lang = _lang(language)
    return [_item_card(i) for i in rows or [] if i.get("id") and (not lang or (i.get("language") or "").lower() == lang)]


def categories() -> dict[str, list[str]]:
    return {"languages": LANGUAGES, "moods": MOODS, "genres": GENRES}


async def browse(kind: str, value: str, limit: int = 20) -> list[TrackOut]:
    value = value.strip().lower()
    if kind == "language":
        if value not in LANGUAGES:
            raise SaavnError(f"Unknown language. Use one of: {', '.join(LANGUAGES)}")
        return _tracks(await browse_language(value, limit=limit))
    if kind == "mood":
        if value not in MOODS:
            raise SaavnError(f"Unknown mood. Use one of: {', '.join(MOODS)}")
        return _tracks(await browse_mood(value, limit=limit))
    if value not in GENRES:
        raise SaavnError(f"Unknown genre. Use one of: {', '.join(GENRES)}")
    return _tracks(await browse_genre(value, limit=limit))


async def songs_of_year(year: int, limit: int = 30) -> list[TrackOut]:
    return _tracks(await time_machine(year, limit=limit))


# ======================================================== personal (from the user's own history)
async def mix_for(seed_ids: list[str], size: int = 30) -> list[TrackOut]:
    seeds = [strip_prefix(i) for i in seed_ids if i.startswith(SAAVN_PREFIX)]
    return _tracks(await daily_mix(seeds, size=size)) if seeds else []


async def recommendations_for(history_ids: list[str], limit: int = 20) -> list[TrackOut]:
    seeds = [strip_prefix(i) for i in history_ids if i.startswith(SAAVN_PREFIX)]
    return _tracks(await recommend_from_history(seeds, limit=limit)) if seeds else []


def insights_for(tracks: list[TrackOut]) -> dict[str, Any]:
    summary = Insights.from_songs([_song_dict(t) for t in tracks]).summary()
    # tuples -> lists for JSON
    return {k: ([list(x) for x in v] if isinstance(v, list) else v) for k, v in summary.items()}


def analyze(tracks: list[TrackOut]) -> dict[str, Any]:
    songs = [_song_dict(t) for t in tracks]
    stats = analyze_playlist(songs)
    dupes = find_duplicates(songs)
    moods: dict[str, int] = {}
    for s in songs:
        m = infer_mood(s)
        moods[m] = moods.get(m, 0) + 1
    return {
        **{k: ([list(x) for x in v] if isinstance(v, list) else v) for k, v in stats.items()},
        "duplicates": [{"a": a.get("name"), "b": b.get("name"), "similarity": score} for a, b, score in dupes],
        "moods": dict(sorted(moods.items(), key=lambda kv: -kv[1])),
    }

