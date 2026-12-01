"""Browse screens backed by the Super Admin's catalog tables: genres & moods,
artist pages, album pages, featured playlists and the Home screen."""

from datetime import datetime

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..dependencies import get_current_user, get_db, get_optional_user
from ..exceptions import NotFoundError
from ..models import Album, Artist, FollowedArtist, Genre, LikedSong, MoodGenre, PlayHistory, Playlist, Track, User
from ..repositories import movie_repository, playlist_repository, track_repository
from ..schemas import (
    AlbumDetailOut,
    AlbumOut,
    ArtistDetailOut,
    ArtistOut,
    GenreOut,
    HomeOut,
    PlaylistOut,
    TrackOut,
)
from ..services import saavn_engine as saavn
from ..services import trending as trending_service
from ..services.common import playlist_to_out, snapshot_to_out, track_to_out
from ..utils.time import greeting
from ..services import movies as movie_service
from ..utils.pagination import PageParams, apply_sort, page_params, paginate

router = APIRouter(prefix="/api/catalog", tags=["Catalog & Browse"])


async def _mood_map(db: AsyncSession) -> dict[str, list[str]]:
    rows = (await db.execute(select(MoodGenre))).scalars().all()
    out: dict[str, list[str]] = {}
    for r in rows:
        out.setdefault(r.mood_id, []).append(r.genre_id)
    return out


async def genre_to_out(db: AsyncSession, g: Genre, moods: dict[str, list[str]] | None = None) -> GenreOut:
    moods = moods if moods is not None else await _mood_map(db)
    includes = moods.get(g.id, []) if g.is_mood else []
    names = [g.name]
    if g.is_mood and includes:
        names = list((await db.execute(select(Genre.name).where(Genre.id.in_(includes)))).scalars())
    count = await db.scalar(select(func.count()).select_from(Track).where(Track.genre.in_(names))) or 0
    return GenreOut(
        id=g.id,
        name=g.name,
        color_value=g.color_value,
        is_mood=g.is_mood,
        sort_order=g.sort_order,
        includes_genre_ids=includes,
        track_count=count,
    )


@router.get("/genres", response_model=list[GenreOut])
async def list_genres(db: AsyncSession = Depends(get_db)):
    """Search & Browse: genre and mood cards."""
    genres = (await db.execute(select(Genre).order_by(Genre.is_mood, Genre.sort_order, Genre.name))).scalars().all()
    moods = await _mood_map(db)
    return [await genre_to_out(db, g, moods) for g in genres]


@router.get("/genres/{genre_id}/tracks", response_model=list[TrackOut])
async def genre_tracks(genre_id: str, include_saavn: bool = True, db: AsyncSession = Depends(get_db)):
    """Genre / mood page. Adds JioSaavn songs for the genre name when asked."""
    g = await db.get(Genre, genre_id)
    if g is None:
        raise NotFoundError("Genre not found")
    names = [g.name]
    if g.is_mood:
        ids = (await _mood_map(db)).get(g.id, [])
        names = list((await db.execute(select(Genre.name).where(Genre.id.in_(ids)))).scalars()) if ids else []
    tracks = (await db.execute(select(Track).where(Track.genre.in_(names)).order_by(Track.play_count.desc()))).scalars()
    items = [track_to_out(t) for t in tracks]
    if include_saavn:
        try:
            items.extend(await saavn.search_songs(f"Tamil {g.name}", limit=20))
        except saavn.SaavnError:
            pass
    return items


@router.get("/artists", response_model=list[ArtistOut])
async def list_artists(
    response: Response,
    q: str = "",
    category: str = Query("", description="Category slug, e.g. music-director, singer, hero"),
    sort: str = "name",
    params: PageParams = Depends(page_params),
    db: AsyncSession = Depends(get_db),
):
    stmt = apply_sort(movie_repository.artists_filtered(q, category), sort, movie_repository.ARTIST_SORTS, "name")
    return await movie_service.artists_out(db, await paginate(db, stmt, params, response))


@router.get("/artists/{artist_id}", response_model=ArtistDetailOut)
async def artist_detail(artist_id: str, db: AsyncSession = Depends(get_db), user: User | None = Depends(get_optional_user)):
    """Artist page: profile, popular tracks, albums, follow state."""
    artist = await db.get(Artist, artist_id)
    if artist is None:
        raise NotFoundError("Artist not found")
    tracks = (
        await db.execute(select(Track).where(Track.artist.ilike(f"%{artist.name}%")).order_by(Track.play_count.desc()))
    ).scalars()
    items = [track_to_out(t) for t in tracks]
    if artist.saavn_artist_id:
        try:
            items.extend((await saavn.artist_page(artist.saavn_artist_id))["tracks"])
        except saavn.SaavnError:
            pass
    albums = (
        await db.execute(select(Album).where((Album.artist_id == artist.id) | Album.artist_name.ilike(f"%{artist.name}%")))
    ).scalars().all()
    following = False
    if user:
        following = bool(
            await db.scalar(
                select(func.count()).select_from(FollowedArtist).where(
                    FollowedArtist.user_id == user.id, FollowedArtist.artist_id == artist.id
                )
            )
        )
    return ArtistDetailOut(
        artist=ArtistOut.model_validate(artist),
        tracks=items,
        albums=[AlbumOut.model_validate(a) for a in albums],
        is_following=following,
    )


@router.get("/albums", response_model=list[AlbumOut])
async def list_albums(
    response: Response,
    q: str = "",
    artist: str = "",
    year: int | None = None,
    sort: str = "-release_year",
    params: PageParams = Depends(page_params),
    db: AsyncSession = Depends(get_db),
):
    sorts = {"release_year": Album.release_year, "title": Album.title, "created_at": Album.created_at}
    stmt = select(Album)
    if q:
        stmt = stmt.where(Album.title.ilike(f"%{q}%") | Album.artist_name.ilike(f"%{q}%"))
    if artist:
        stmt = stmt.where(Album.artist_name.ilike(f"%{artist}%"))
    if year is not None:
        stmt = stmt.where(Album.release_year == year)
    return await paginate(db, apply_sort(stmt, sort, sorts, "-release_year"), params, response)


@router.get("/albums/{album_id}", response_model=AlbumDetailOut)
async def album_detail(album_id: str, db: AsyncSession = Depends(get_db)):
    """Album page: cover, release info and tracklist."""
    album = await db.get(Album, album_id)
    if album is None:
        raise NotFoundError("Album not found")
    tracks = [track_to_out(t) for t in (await db.execute(select(Track).where(func.lower(Track.album) == album.title.lower()))).scalars()]
    return AlbumDetailOut(
        album=AlbumOut.model_validate(album),
        tracks=tracks,
        total_duration_seconds=sum(t.duration_seconds for t in tracks),
    )


@router.get("/playlists/featured", response_model=list[PlaylistOut])
async def featured_playlists(db: AsyncSession = Depends(get_db)):
    return [playlist_to_out(f.playlist, with_songs=False) for f in await playlist_repository.list_featured(db)]


@router.get("/playlists/{playlist_id}", response_model=PlaylistOut)
async def official_playlist(playlist_id: str, db: AsyncSession = Depends(get_db)):
    p = await playlist_repository.get_official(db, playlist_id)
    if p is None:
        raise NotFoundError("Playlist not found")
    return playlist_to_out(p)


@router.get("/home", response_model=HomeOut)
async def home(
    hour: int | None = Query(None, ge=0, le=23, description="Device local hour, for the greeting"),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Home screen in one call: greeting, Recently Played, Trending, Featured Playlists, Recommended Mixes."""
    now = datetime.now()
    if hour is not None:
        now = now.replace(hour=hour)

    # Recently played: latest play per track.
    history = (
        await db.execute(select(PlayHistory).where(PlayHistory.user_id == user.id).order_by(PlayHistory.played_at.desc()).limit(60))
    ).scalars()
    recent: list[TrackOut] = []
    seen: set[str] = set()
    for h in history:
        if h.track_id not in seen:
            seen.add(h.track_id)
            recent.append(snapshot_to_out(h))
        if len(recent) >= 12:
            break

    chart = await trending_service.chart(db, limit=10)
    trending = [snapshot_to_out(r) for r in chart] or [track_to_out(t) for t in await track_repository.most_played(db, 10)]

    featured = [playlist_to_out(f.playlist, with_songs=False) for f in await playlist_repository.list_featured(db)]

    # Mixes: the genres of the user's liked/played admin tracks, most first.
    liked_ids = list((await db.execute(select(LikedSong.track_id).where(LikedSong.user_id == user.id))).scalars())
    counts: dict[str, int] = {}
    for t in (await db.execute(select(Track).where(Track.id.in_(liked_ids + list(seen))))).scalars():
        if t.genre:
            counts[t.genre] = counts.get(t.genre, 0) + 1
    genre_names = sorted(counts, key=lambda k: -counts[k]) or list(
        (await db.execute(select(Genre.name).where(Genre.is_mood.is_(False)).order_by(Genre.sort_order))).scalars()
    )
    mixes: list[PlaylistOut] = []
    first_name = user.name.split(" ")[0] if user.name else "you"
    for name in genre_names[:4]:
        songs = (await db.execute(select(Track).where(Track.genre == name).order_by(Track.play_count.desc()).limit(25))).scalars().all()
        if not songs:
            continue
        mixes.append(
            PlaylistOut(
                id=f"mix_{name}",
                title=f"{name} Mix",
                description=f"Made for {first_name}",
                cover_url=songs[0].cover_url,
                is_official=True,
                song_count=len(songs),
            )
        )

    return HomeOut(
        greeting=greeting(now.hour),
        user_name=user.name,
        recently_played=recent,
        trending=trending,
        featured_playlists=featured,
        recommended_mixes=mixes,
    )


@router.get("/mixes/{genre_name}", response_model=list[TrackOut])
async def mix_tracks(genre_name: str, db: AsyncSession = Depends(get_db)):
    """Tracks of a Recommended Mix (id ``mix_<genre>`` from /home)."""
    name = genre_name.removeprefix("mix_")
    rows = (await db.execute(select(Track).where(Track.genre == name).order_by(Track.play_count.desc()).limit(50))).scalars()
    return [track_to_out(t) for t in rows]
