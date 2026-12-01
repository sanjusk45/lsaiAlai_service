"""Movie and artist-category rules shared by the public and admin routers."""

import re

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import ROLE_TO_CATEGORY, Artist, ArtistCategory, ArtistCategoryLink, Movie, MovieCast, MovieTrack
from ..repositories import movie_repository
from ..schemas import ArtistOut, CastMemberOut, MovieDetailOut, MovieOut, TrackOut
from . import saavn_engine as saavn
from .common import snapshot_to_out

DEFAULT_CATEGORIES = [
    ("Music Director", "music-director"),
    ("Singer", "singer"),
    ("Lyricist", "lyricist"),
    ("Hero", "hero"),
    ("Heroine", "heroine"),
    ("Director", "director"),
]


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "category"


# ---------------- artists with categories
async def artists_out(db: AsyncSession, artists: list[Artist]) -> list[ArtistOut]:
    slugs = await movie_repository.slugs_for_artists(db, [a.id for a in artists])
    out = []
    for a in artists:
        item = ArtistOut.model_validate(a)
        item.categories = slugs.get(a.id, [])
        out.append(item)
    return out


async def ensure_category(db: AsyncSession, artist_id: str, slug: str) -> None:
    cat = await movie_repository.category_by_slug(db, slug)
    if cat is None:
        return
    exists = (
        await db.execute(
            select(ArtistCategoryLink).where(ArtistCategoryLink.artist_id == artist_id, ArtistCategoryLink.category_id == cat.id)
        )
    ).scalar_one_or_none()
    if exists is None:
        db.add(ArtistCategoryLink(artist_id=artist_id, category_id=cat.id))


async def set_categories(db: AsyncSession, artist_id: str, category_ids: list[str]) -> None:
    await db.execute(delete(ArtistCategoryLink).where(ArtistCategoryLink.artist_id == artist_id))
    valid = set((await db.execute(select(ArtistCategory.id).where(ArtistCategory.id.in_(category_ids)))).scalars())
    for cid in dict.fromkeys(category_ids):
        if cid in valid:
            db.add(ArtistCategoryLink(artist_id=artist_id, category_id=cid))


# ---------------- movies
async def movie_out(db: AsyncSession, m: Movie, artists: dict[str, Artist] | None = None) -> MovieOut:
    if artists is None:
        artists = await movie_repository.artists_by_ids(db, [c.artist_id for c in m.cast])
    out = MovieOut.model_validate(m)
    out.heroes = [artists[c.artist_id].name for c in m.cast if c.role == "hero" and c.artist_id in artists]
    out.song_count = len(m.tracks)
    return out


async def movies_out(db: AsyncSession, movies: list[Movie]) -> list[MovieOut]:
    artists = await movie_repository.artists_by_ids(db, list({c.artist_id for m in movies for c in m.cast}))
    return [await movie_out(db, m, artists) for m in movies]


async def movie_tracks(m: Movie, include_saavn: bool = True) -> list[TrackOut]:
    """Linked songs; if none are linked, the JioSaavn soundtrack album."""
    tracks = [snapshot_to_out(t) for t in m.tracks]
    if not tracks and include_saavn and m.saavn_album_id:
        try:
            tracks = (await saavn.album(m.saavn_album_id))["tracks"]
        except saavn.SaavnError:
            tracks = []
    return tracks


async def movie_detail(db: AsyncSession, m: Movie) -> MovieDetailOut:
    artists = await movie_repository.artists_by_ids(db, [c.artist_id for c in m.cast])
    cast = [
        CastMemberOut(
            artist_id=c.artist_id,
            name=artists[c.artist_id].name if c.artist_id in artists else "",
            photo_url=artists[c.artist_id].photo_url if c.artist_id in artists else "",
            role=c.role,
            character_name=c.character_name,
            position=c.position,
        )
        for c in m.cast
    ]
    return MovieDetailOut(movie=await movie_out(db, m, artists), cast=cast, tracks=await movie_tracks(m))


async def add_cast(db: AsyncSession, m: Movie, artist: Artist, role: str, character_name: str = "", position: int | None = None) -> MovieCast:
    member = MovieCast(
        artist_id=artist.id,
        role=role,
        character_name=character_name,
        position=position if position is not None else len(m.cast),
    )
    m.cast.append(member)
    if role in ROLE_TO_CATEGORY:  # e.g. adding a hero puts the artist in "Hero"
        await ensure_category(db, artist.id, ROLE_TO_CATEGORY[role])
    if role == "music_director" and not m.music_director_name:
        m.music_director_name = artist.name
    if role == "director" and not m.director_name:
        m.director_name = artist.name
    return member


def add_track(m: Movie, snap: dict, position: int | None = None) -> MovieTrack:
    row = MovieTrack(position=position if position is not None else len(m.tracks), **snap)
    m.tracks.append(row)
    return row


def snap_from_track(t: TrackOut) -> dict:
    return {
        "track_id": t.id,
        "title": t.title,
        "artist": t.artist,
        "album": t.album,
        "cover_url": t.cover_url,
        "audio_url": t.audio_url,
        "duration_seconds": t.duration_seconds,
        "source": t.source,
    }


async def import_from_saavn(db: AsyncSession, album_id_or_url: str, created_by: str, **extra) -> Movie:
    """New movie from a JioSaavn soundtrack album, with all its songs."""
    data = await saavn.album(album_id_or_url)
    m = Movie(
        title=data["title"],
        release_year=data.get("release_year"),
        music_director_name=data.get("artist_name", ""),
        poster_url=data.get("cover_url", ""),
        production_house=data.get("label", ""),
        saavn_album_id=data["id"].removeprefix(saavn.SAAVN_PREFIX),
        created_by=created_by,
        **{k: v for k, v in extra.items() if v},
    )
    m.cast = []
    m.tracks = []
    for i, t in enumerate(data["tracks"]):
        add_track(m, snap_from_track(t), i)
    db.add(m)
    await db.flush()
    return m
