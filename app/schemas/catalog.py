"""Artists, albums, genres, Home and Search."""

from pydantic import BaseModel, Field

from .common import ORM
from .playlist import PlaylistOut
from .track import TrackOut


class ArtistOut(ORM):
    id: str
    name: str
    photo_url: str = ""
    bio: str = ""
    monthly_listeners: int = 0
    saavn_artist_id: str = ""
    categories: list[str] = []  # category slugs, e.g. ["music-director", "singer"]


class ArtistIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    photo_url: str = ""
    bio: str = ""
    monthly_listeners: int = 0
    saavn_artist_id: str = ""


class AlbumOut(ORM):
    id: str
    title: str
    artist_name: str = ""
    artist_id: str | None = None
    cover_url: str = ""
    release_year: int | None = None
    label: str = ""


class AlbumIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    artist_name: str = ""
    artist_id: str | None = None
    cover_url: str = ""
    release_year: int | None = Field(default=None, ge=1900, le=2100)
    label: str = ""


class ArtistDetailOut(BaseModel):
    artist: ArtistOut
    tracks: list[TrackOut]
    albums: list["AlbumOut"]
    is_following: bool = False


class AlbumDetailOut(BaseModel):
    album: AlbumOut
    tracks: list[TrackOut]
    total_duration_seconds: int


class GenreOut(BaseModel):
    id: str
    name: str
    color_value: int
    is_mood: bool
    sort_order: int = 0
    includes_genre_ids: list[str] = []
    track_count: int = 0


class GenreIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    color_value: int = 0xFF1DB954
    is_mood: bool = False
    sort_order: int = 0
    includes_genre_ids: list[str] = []


class HomeOut(BaseModel):
    greeting: str
    user_name: str
    recently_played: list[TrackOut]
    trending: list[TrackOut]
    featured_playlists: list[PlaylistOut]
    recommended_mixes: list[PlaylistOut]


class SearchOut(BaseModel):
    query: str
    tracks: list[TrackOut]
    artists: list[ArtistOut]
    albums: list[AlbumOut]


ArtistDetailOut.model_rebuild()


class SaavnArtistPageOut(BaseModel):
    """JioSaavn artist page: songs and albums of a Tamil music director / singer."""

    id: str
    name: str
    photo_url: str = ""
    bio: str = ""
    tracks: list[TrackOut]
    albums: list[AlbumOut]


class SaavnAlbumOut(AlbumOut):
    """Full movie album from JioSaavn."""

    song_count: int = 0
    tracks: list[TrackOut]

