"""JioSaavn (saavnapi) responses beyond plain tracks."""

from pydantic import BaseModel

from .catalog import AlbumOut, ArtistOut
from .track import TrackOut


class SaavnPlaylistCardOut(BaseModel):
    id: str
    title: str
    cover_url: str = ""
    song_count: int | None = None
    follower_count: int | None = None
    language: str = ""
    url: str = ""


class SaavnPlaylistOut(SaavnPlaylistCardOut):
    tracks: list[TrackOut]


class SaavnItemOut(BaseModel):
    """Home item: a song, album or playlist (see ``type``)."""

    id: str
    type: str = ""
    title: str
    subtitle: str = ""
    cover_url: str = ""
    language: str = ""
    year: int | None = None
    release_date: str = ""
    song_count: int | None = None
    url: str = ""


class SaavnSearchAllOut(BaseModel):
    songs: list[TrackOut]
    albums: list[AlbumOut]
    artists: list[ArtistOut]
    playlists: list[SaavnPlaylistCardOut]


class SaavnArtistFullOut(BaseModel):
    id: str
    name: str
    photo_url: str = ""
    bio: str = ""
    follower_count: int | None = None
    fan_count: int | None = None
    is_verified: bool = False
    dominant_language: str = ""
    dominant_type: str = ""
    dob: str = ""
    wiki: str = ""
    top_songs: list[TrackOut]
    top_albums: list[AlbumOut]
    singles: list[TrackOut]
    similar_artists: list[ArtistOut]


class SaavnHomeOut(BaseModel):
    trending: list[SaavnItemOut]
    new_releases: list[SaavnItemOut]
    charts: list[SaavnPlaylistCardOut]
    featured_playlists: list[SaavnPlaylistCardOut]


class SaavnCategoriesOut(BaseModel):
    languages: list[str]
    moods: list[str]
    genres: list[str]


class MoodOut(BaseModel):
    track_id: str
    title: str
    mood: str
