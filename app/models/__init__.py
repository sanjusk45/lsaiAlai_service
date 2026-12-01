"""Database tables, one module per area. Importing this package registers
every table with SQLAlchemy."""

from ..core.database import Base
from .base import TrackSnapshot
from .user import ActivityLog, LoginAttempt, PasswordResetToken, RefreshToken, SuperAdmin, User, UserSettings
from .catalog import Album, Artist, Genre, MoodGenre, Track
from .playlist import FeaturedPlaylist, Playlist, PlaylistSong, SavedPlaylist
from .trending import TrendingRefresh, TrendingTrack
from .library import Download, FollowedArtist, LikedSong, PlayHistory
from .moderation import Report, ScanLog
from .movie import CAST_ROLES, ROLE_TO_CATEGORY, ArtistCategory, ArtistCategoryLink, Movie, MovieCast, MovieTrack

__all__ = [
    "ActivityLog",
    "Album",
    "Artist",
    "ArtistCategory",
    "ArtistCategoryLink",
    "Base",
    "CAST_ROLES",
    "Download",
    "FeaturedPlaylist",
    "FollowedArtist",
    "Genre",
    "LikedSong",
    "LoginAttempt",
    "MoodGenre",
    "Movie",
    "MovieCast",
    "MovieTrack",
    "PasswordResetToken",
    "PlayHistory",
    "Playlist",
    "PlaylistSong",
    "ROLE_TO_CATEGORY",
    "RefreshToken",
    "Report",
    "SavedPlaylist",
    "ScanLog",
    "SuperAdmin",
    "Track",
    "TrackSnapshot",
    "TrendingRefresh",
    "TrendingTrack",
    "User",
    "UserSettings",
]
