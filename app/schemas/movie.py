"""Movies, cast & crew, and artist categories."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from .common import ORM
from .track import TrackOut, TrackRef

CastRole = Literal["hero", "heroine", "villain", "supporting", "director", "music_director", "singer", "lyricist", "producer"]
MovieStatus = Literal["released", "upcoming"]


# ---------------- artist categories
class ArtistCategoryOut(ORM):
    id: str
    name: str
    slug: str
    description: str = ""
    sort_order: int = 0
    artist_count: int = 0


class ArtistCategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    slug: str | None = Field(default=None, max_length=80, pattern=r"^[a-z0-9-]+$")
    description: str = ""
    sort_order: int = 0


class ArtistCategoriesIn(BaseModel):
    category_ids: list[str]


# ---------------- movies
class CastMemberOut(BaseModel):
    artist_id: str
    name: str
    photo_url: str = ""
    role: str
    character_name: str = ""
    position: int = 0


class CastIn(BaseModel):
    artist_id: str
    role: CastRole
    character_name: str = Field(default="", max_length=120)
    position: int | None = Field(default=None, ge=0)


class MovieOut(ORM):
    id: str
    title: str
    release_year: int | None = None
    release_date: date | None = None
    language: str = "tamil"
    genre: str = ""
    status: str = "released"
    director_name: str = ""
    music_director_name: str = ""
    production_house: str = ""
    poster_url: str = ""
    backdrop_url: str = ""
    synopsis: str = ""
    runtime_minutes: int | None = None
    saavn_album_id: str = ""
    album_id: str | None = None
    heroes: list[str] = []
    song_count: int = 0


class MovieDetailOut(BaseModel):
    movie: MovieOut
    cast: list[CastMemberOut]
    tracks: list[TrackOut]


class MovieIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    release_year: int | None = Field(default=None, ge=1931, le=2100)
    release_date: date | None = None
    language: str = Field(default="tamil", max_length=40)
    genre: str = Field(default="", max_length=120)
    status: MovieStatus = "released"
    director_name: str = ""
    music_director_name: str = ""
    production_house: str = ""
    poster_url: str = ""
    backdrop_url: str = ""
    synopsis: str = ""
    runtime_minutes: int | None = Field(default=None, ge=1, le=600)
    saavn_album_id: str = ""
    album_id: str | None = None


class MovieUpdateIn(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    release_year: int | None = Field(default=None, ge=1931, le=2100)
    release_date: date | None = None
    language: str | None = Field(default=None, max_length=40)
    genre: str | None = Field(default=None, max_length=120)
    status: MovieStatus | None = None
    director_name: str | None = None
    music_director_name: str | None = None
    production_house: str | None = None
    poster_url: str | None = None
    backdrop_url: str | None = None
    synopsis: str | None = None
    runtime_minutes: int | None = Field(default=None, ge=1, le=600)
    saavn_album_id: str | None = None
    album_id: str | None = None


class MovieTrackIn(TrackRef):
    track_id: str
    position: int | None = Field(default=None, ge=0)


class MovieImportIn(BaseModel):
    """Create a movie from a JioSaavn album (id, saavn_<id> or album URL)."""

    album_id_or_url: str = Field(min_length=1)
    genre: str = ""
    status: MovieStatus = "released"
    director_name: str = ""
