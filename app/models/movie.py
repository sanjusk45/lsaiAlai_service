"""Tamil movies, their cast & crew (heroes, heroines, directors, music
directors, singers...), their songs, and artist categories."""

from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..core.database import Base
from ..utils.ids import new_id
from ..utils.time import utcnow
from .base import TrackSnapshot

# Roles a person can have in a movie.
CAST_ROLES = ("hero", "heroine", "villain", "supporting", "director", "music_director", "singer", "lyricist", "producer")

# Adding someone to a movie in one of these roles also puts them in the matching category.
ROLE_TO_CATEGORY = {
    "hero": "hero",
    "heroine": "heroine",
    "director": "director",
    "music_director": "music-director",
    "singer": "singer",
    "lyricist": "lyricist",
}


class ArtistCategory(Base):
    """Music Director, Singer, Lyricist, Hero, Heroine, Director, ..."""

    __tablename__ = "artist_categories"
    __table_args__ = (Index("ix_artist_categories_order", "sort_order"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("ac_"))
    name: Mapped[str] = mapped_column(String(80), unique=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ArtistCategoryLink(Base):
    """An artist can be in several categories (e.g. Music Director and Singer)."""

    __tablename__ = "artist_category_links"
    __table_args__ = (
        UniqueConstraint("artist_id", "category_id"),
        Index("ix_artist_category_links_category", "category_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    artist_id: Mapped[str] = mapped_column(ForeignKey("artists.id", ondelete="CASCADE"))
    category_id: Mapped[str] = mapped_column(ForeignKey("artist_categories.id", ondelete="CASCADE"))


class Movie(Base):
    __tablename__ = "movies"
    __table_args__ = (
        Index("ix_movies_title", "title"),
        Index("ix_movies_language_year", "language", "release_year"),
        Index("ix_movies_year", "release_year"),
        Index("ix_movies_status", "status"),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("mv_"))
    title: Mapped[str] = mapped_column(String(200))
    release_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    release_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    language: Mapped[str] = mapped_column(String(40), default="tamil")
    genre: Mapped[str] = mapped_column(String(120), default="")  # Action, Drama, Thriller...
    status: Mapped[str] = mapped_column(String(20), default="released")  # released | upcoming
    director_name: Mapped[str] = mapped_column(String(200), default="")
    music_director_name: Mapped[str] = mapped_column(String(200), default="")
    production_house: Mapped[str] = mapped_column(String(200), default="")
    poster_url: Mapped[str] = mapped_column(Text, default="")
    backdrop_url: Mapped[str] = mapped_column(Text, default="")
    synopsis: Mapped[str] = mapped_column(Text, default="")
    runtime_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # JioSaavn album with the full soundtrack (e.g. Leo = 49113982).
    saavn_album_id: Mapped[str] = mapped_column(String(40), default="")
    album_id: Mapped[str | None] = mapped_column(ForeignKey("albums.id", ondelete="SET NULL"), nullable=True)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    cast: Mapped[list["MovieCast"]] = relationship(
        back_populates="movie", cascade="all, delete-orphan", order_by="MovieCast.position", lazy="selectin"
    )
    tracks: Mapped[list["MovieTrack"]] = relationship(
        back_populates="movie", cascade="all, delete-orphan", order_by="MovieTrack.position", lazy="selectin"
    )


class MovieCast(Base):
    """A person's role in a movie: hero, heroine, villain, director, music director..."""

    __tablename__ = "movie_cast"
    __table_args__ = (
        UniqueConstraint("movie_id", "artist_id", "role"),
        Index("ix_movie_cast_movie_position", "movie_id", "position"),
        Index("ix_movie_cast_artist_role", "artist_id", "role"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    movie_id: Mapped[str] = mapped_column(ForeignKey("movies.id", ondelete="CASCADE"))
    artist_id: Mapped[str] = mapped_column(ForeignKey("artists.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(30))
    character_name: Mapped[str] = mapped_column(String(120), default="")
    position: Mapped[int] = mapped_column(Integer, default=0)

    movie: Mapped[Movie] = relationship(back_populates="cast")


class MovieTrack(TrackSnapshot, Base):
    """Songs of a movie, in soundtrack order (Super Admin uploads or JioSaavn songs)."""

    __tablename__ = "movie_tracks"
    __table_args__ = (
        UniqueConstraint("movie_id", "track_id"),
        Index("ix_movie_tracks_movie_position", "movie_id", "position"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    movie_id: Mapped[str] = mapped_column(ForeignKey("movies.id", ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(Integer, default=0)

    movie: Mapped[Movie] = relationship(back_populates="tracks")
