"""Super Admin Studio: Dashboard, Catalog (upload/edit/delete), Albums &
Playlists, Artists & Genres, Users, Reports & Scan Logs."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..core.config import get_settings
from ..dependencies import catalog_admin, get_db, require_admin, require_moderator, users_admin
from ..exceptions import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from ..models import (
    ActivityLog,
    Album,
    Artist,
    Genre,
    LikedSong,
    MoodGenre,
    PlayHistory,
    Playlist,
    PlaylistSong,
    Report,
    ScanLog,
    Track,
    User,
)
from ..repositories import movie_repository, playlist_repository, super_admin_repository, track_repository, user_repository
from ..schemas import (
    LoginAttemptOut,
    ActivityOut,
    AssignSuperAdminIn,
    AlbumIn,
    AlbumOut,
    ArtistIn,
    ArtistOut,
    BanIn,
    DashboardOut,
    GenreIn,
    GenreOut,
    OfficialPlaylistIn,
    PlaylistOut,
    ReportOut,
    ReportStatusIn,
    RoleIn,
    ScanLogOut,
    SuspendIn,
    TrackOut,
    TrackUpdateIn,
    UserDetailOut,
    UserOut,
)
from ..services import storage
from ..services.common import log_activity, playlist_to_out, track_to_out
from ..services import tokens
from ..services.playlists import feature, unfeature
from ..services.super_admins import make_super_admin, remove_super_admin
from .catalog import genre_to_out
from ..services import movies as movie_service
from ..utils.pagination import PageParams, apply_sort, page_params, paginate, paginate_list

settings = get_settings()
router = APIRouter(prefix="/api/admin", tags=["Super Admin"])



# ============================================================ Dashboard
@router.get("/dashboard", response_model=DashboardOut)
async def dashboard(_: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    now = datetime.now(timezone.utc)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = day_start.replace(day=1)

    async def count(model, *where):
        return await db.scalar(select(func.count()).select_from(model).where(*where)) or 0

    top = await track_repository.most_played(db, 5)
    alerts = (
        await db.execute(select(ScanLog).where(ScanLog.result != "passed").order_by(ScanLog.created_at.desc()).limit(5))
    ).scalars().all()
    return DashboardOut(
        total_users=await count(User),
        total_songs=await count(Track),
        streams_today=await count(PlayHistory, PlayHistory.played_at >= day_start),
        streams_this_month=await count(PlayHistory, PlayHistory.played_at >= month_start),
        storage_used_mb=round(await db.scalar(select(func.coalesce(func.sum(Track.file_size_mb), 0))) or 0, 3),
        storage_quota_mb=settings.STORAGE_QUOTA_MB,
        open_reports=await count(Report, Report.status == "open"),
        top_tracks=[track_to_out(t) for t in top],
        scan_alerts=[ScanLogOut.model_validate(a) for a in alerts],
    )


# ============================================================ Catalog (tracks)
@router.get("/tracks", response_model=list[TrackOut])
async def list_tracks(
    response: Response,
    q: str = "",
    genre: str = "",
    artist: str = "",
    album: str = "",
    movie_id: str = "",
    min_duration: int | None = Query(None, ge=0),
    max_duration: int | None = Query(None, ge=0),
    uploaded_from: datetime | None = None,
    uploaded_to: datetime | None = None,
    sort: str = "-created_at",
    params: PageParams = Depends(page_params),
    _: User = Depends(catalog_admin),
    db: AsyncSession = Depends(get_db),
):
    """Catalog Manager list with every filter (total in ``X-Total-Count``)."""
    stmt = track_repository.filtered(q, genre, artist, album, movie_id, min_duration, max_duration, uploaded_from, uploaded_to)
    stmt = apply_sort(stmt, sort, track_repository.TRACK_SORTS, "-created_at")
    return [track_to_out(t) for t in await paginate(db, stmt, params, response)]


async def _scan_upload(db: AsyncSession, track: Track, audio: storage.StoredFile, head: bytes) -> None:
    """Basic automated checks recorded in scan_logs. A real copyright
    fingerprint service can be plugged in here later."""
    looks_audio = head[:3] == b"ID3" or head[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2") or head[4:8] == b"ftyp" or head[:4] in (
        b"RIFF",
        b"OggS",
        b"fLaC",
    )
    db.add(
        ScanLog(
            track_id=track.id,
            track_title=track.title,
            scan_type="File integrity",
            result="passed" if looks_audio else "flagged",
            detail=f"{audio.content_type}, {audio.size_mb} MB"
            + ("" if looks_audio else " — file header is not a recognised audio format"),
        )
    )
    dupes = await db.scalar(
        select(func.count()).select_from(Track).where(
            func.lower(Track.title) == track.title.lower(), func.lower(Track.artist) == track.artist.lower(), Track.id != track.id
        )
    )
    db.add(
        ScanLog(
            track_id=track.id,
            track_title=track.title,
            scan_type="Duplicate check",
            result="flagged" if dupes else "passed",
            detail=f"{dupes} existing track(s) with the same title and artist" if dupes else "No duplicate in the catalog",
        )
    )


@router.post("/upload-track", response_model=TrackOut, status_code=201)
async def upload_track(
    title: str = Form(..., min_length=1),
    artist: str = Form(..., min_length=1),
    album: str = Form(""),
    genre: str = Form(""),
    duration_seconds: int = Form(0, ge=0),
    lyrics: str = Form(""),
    cover_url: str = Form("", description="Use an existing image URL instead of uploading cover_file"),
    audio_file: UploadFile = File(...),
    cover_file: UploadFile | None = File(None),
    admin: User = Depends(catalog_admin),
    db: AsyncSession = Depends(get_db),
):
    """Catalog → Upload New Track (multipart/form-data)."""
    head = await audio_file.read(16)
    await audio_file.seek(0)
    audio = await storage.save_upload(audio_file, "audio", "audio")
    cover = await storage.save_upload(cover_file, "covers", "image") if cover_file and cover_file.filename else None
    track = Track(
        title=title.strip(),
        artist=artist.strip(),
        album=album.strip() or "Tamil Single",
        genre=genre.strip(),
        duration_seconds=duration_seconds,
        lyrics=lyrics,
        audio_url=audio.url,
        audio_path=audio.path,
        cover_url=cover.url if cover else cover_url.strip(),
        cover_path=cover.path if cover else "",
        file_size_mb=audio.size_mb,
        uploaded_by=admin.id,
    )
    db.add(track)
    await db.flush()
    await _scan_upload(db, track, audio, head)
    await log_activity(db, admin.id, f'Uploaded "{track.title}"')
    await db.commit()
    return track_to_out(track)


@router.patch("/tracks/{track_id}", response_model=TrackOut)
async def edit_track(track_id: str, body: TrackUpdateIn, admin: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    """Catalog → Edit details (title, artist, album, genre, length, lyrics)."""
    track = await db.get(Track, track_id)
    if track is None:
        raise NotFoundError("Track not found")
    changes = body.model_dump(exclude_unset=True)
    if changes.get("cover_url") and changes["cover_url"] != track.cover_url:
        await storage.delete_file(track.cover_path)  # an uploaded cover is no longer used
        track.cover_path = ""
    for field, value in changes.items():
        setattr(track, field, value.strip() if isinstance(value, str) and field != "lyrics" else value)
    await log_activity(db, admin.id, f'Edited "{track.title}"')
    await db.commit()
    return track_to_out(track)


@router.put("/tracks/{track_id}/files", response_model=TrackOut)
async def replace_track_files(
    track_id: str,
    audio_file: UploadFile | None = File(None),
    cover_file: UploadFile | None = File(None),
    admin: User = Depends(catalog_admin),
    db: AsyncSession = Depends(get_db),
):
    """Replace the audio and/or cover of an existing track."""
    track = await db.get(Track, track_id)
    if track is None:
        raise NotFoundError("Track not found")
    if audio_file and audio_file.filename:
        head = await audio_file.read(16)
        await audio_file.seek(0)
        audio = await storage.save_upload(audio_file, "audio", "audio")
        await storage.delete_file(track.audio_path)
        track.audio_url, track.audio_path, track.file_size_mb = audio.url, audio.path, audio.size_mb
        await _scan_upload(db, track, audio, head)
    if cover_file and cover_file.filename:
        cover = await storage.save_upload(cover_file, "covers", "image")
        await storage.delete_file(track.cover_path)
        track.cover_url, track.cover_path = cover.url, cover.path
    await db.commit()
    return track_to_out(track)


@router.delete("/tracks/{track_id}", status_code=204)
async def delete_track(track_id: str, admin: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    """Deletes the row and its files in storage."""
    track = await db.get(Track, track_id)
    if track is None:
        raise NotFoundError("Track not found")
    paths = [track.audio_path, track.cover_path]
    title = track.title
    await db.delete(track)
    await db.execute(delete(PlaylistSong).where(PlaylistSong.track_id == track_id))
    await log_activity(db, admin.id, f'Deleted "{title}"')
    await db.commit()
    for p in paths:
        await storage.delete_file(p)


@router.post("/uploads/image")
async def upload_image(file: UploadFile = File(...), _: User = Depends(catalog_admin)):
    """Upload a cover/photo for albums, playlists or artists; returns its URL."""
    stored = await storage.save_upload(file, "images", "image")
    return {"url": stored.url, "path": stored.path}


# ============================================================ Albums
ALBUM_SORTS = {"created_at": Album.created_at, "title": Album.title, "release_year": Album.release_year}


def albums_filtered(q: str = "", artist: str = "", year_from: int | None = None, year_to: int | None = None):
    stmt = select(Album)
    if q:
        stmt = stmt.where(or_(Album.title.ilike(f"%{q}%"), Album.label.ilike(f"%{q}%")))
    if artist:
        stmt = stmt.where(Album.artist_name.ilike(f"%{artist}%"))
    if year_from is not None:
        stmt = stmt.where(Album.release_year >= year_from)
    if year_to is not None:
        stmt = stmt.where(Album.release_year <= year_to)
    return stmt


@router.get("/albums", response_model=list[AlbumOut])
async def list_albums(
    response: Response,
    q: str = "",
    artist: str = "",
    year_from: int | None = None,
    year_to: int | None = None,
    sort: str = "-created_at",
    params: PageParams = Depends(page_params),
    _: User = Depends(catalog_admin),
    db: AsyncSession = Depends(get_db),
):
    stmt = apply_sort(albums_filtered(q, artist, year_from, year_to), sort, ALBUM_SORTS, "-created_at")
    return await paginate(db, stmt, params, response)


@router.post("/albums", response_model=AlbumOut, status_code=201)
async def create_album(body: AlbumIn, admin: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    album = Album(**body.model_dump())
    db.add(album)
    await log_activity(db, admin.id, f'Created album "{album.title}"')
    await db.commit()
    return album


@router.put("/albums/{album_id}", response_model=AlbumOut)
async def update_album(album_id: str, body: AlbumIn, _: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    album = await db.get(Album, album_id)
    if album is None:
        raise NotFoundError("Album not found")
    old_title = album.title
    for field, value in body.model_dump().items():
        setattr(album, field, value)
    if old_title != album.title:  # keep tracks linked to the renamed album
        for t in (await db.execute(select(Track).where(Track.album == old_title))).scalars():
            t.album = album.title
    await db.commit()
    return album


@router.delete("/albums/{album_id}", status_code=204)
async def delete_album(album_id: str, _: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    album = await db.get(Album, album_id)
    if album is None:
        raise NotFoundError("Album not found")
    await db.delete(album)
    await db.commit()


# ============================================================ Official / featured playlists
async def _official(db: AsyncSession, playlist_id: str) -> Playlist:
    p = await playlist_repository.get_official(db, playlist_id)
    if p is None:
        raise NotFoundError("Playlist not found")
    return p


async def _set_songs(db: AsyncSession, p: Playlist, track_ids: list[str]) -> None:
    tracks = await track_repository.get_by_ids(db, track_ids)
    missing = [tid for tid in track_ids if tid not in tracks]
    if missing:
        raise BadRequestError(f"Unknown track ids: {', '.join(missing[:5])}")
    p.songs = [
        PlaylistSong(
            position=i,
            track_id=t.id,
            title=t.title,
            artist=t.artist,
            album=t.album,
            cover_url=t.cover_url,
            audio_url=t.audio_url,
            duration_seconds=t.duration_seconds,
            source="Admin Supabase",
        )
        for i, t in enumerate(tracks[tid] for tid in track_ids)
    ]


@router.get("/playlists", response_model=list[PlaylistOut])
async def list_official(
    response: Response,
    q: str = "",
    featured: bool | None = Query(None, description="true = only featured, false = only not featured"),
    params: PageParams = Depends(page_params),
    _: User = Depends(catalog_admin),
    db: AsyncSession = Depends(get_db),
):
    rows = await playlist_repository.list_official(db)
    if q:
        rows = [p for p in rows if q.lower() in p.title.lower() or q.lower() in p.description.lower()]
    if featured is not None:
        rows = [p for p in rows if p.is_featured == featured]
    return [playlist_to_out(p) for p in paginate_list(rows, params, response)]


@router.post("/playlists", response_model=PlaylistOut, status_code=201)
async def create_official(body: OfficialPlaylistIn, admin: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    p = Playlist(title=body.title, description=body.description, cover_url=body.cover_url, is_official=True)
    p.songs = []
    p.featured = None
    await _set_songs(db, p, body.track_ids)
    db.add(p)
    if body.is_featured:
        await feature(db, p, admin.id)
    await log_activity(db, admin.id, f'Created playlist "{p.title}"')
    await db.commit()
    return playlist_to_out(p)


@router.put("/playlists/{playlist_id}", response_model=PlaylistOut)
async def update_official(playlist_id: str, body: OfficialPlaylistIn, admin: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    p = await _official(db, playlist_id)
    p.title, p.description, p.cover_url = body.title, body.description, body.cover_url
    if body.is_featured and p.featured is None:
        await feature(db, p, admin.id)
    elif not body.is_featured and p.featured is not None:
        unfeature(p)
    await _set_songs(db, p, body.track_ids)
    await db.commit()
    return playlist_to_out(p)


@router.patch("/playlists/{playlist_id}/feature", response_model=PlaylistOut)
async def toggle_featured(playlist_id: str, admin: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    """Pin / unpin a playlist on the user Home screen (adds/removes its
    featured_playlists row; use /api/admin/featured-playlists for order and dates)."""
    p = await _official(db, playlist_id)
    if p.featured is None:
        await feature(db, p, admin.id)
    else:
        unfeature(p)
    await log_activity(db, admin.id, f'{"Featured" if p.featured else "Unfeatured"} "{p.title}"')
    await db.commit()
    return playlist_to_out(p)


@router.delete("/playlists/{playlist_id}", status_code=204)
async def delete_official(playlist_id: str, _: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    p = await _official(db, playlist_id)
    await db.delete(p)
    await db.commit()


# ============================================================ Artists
@router.get("/artists", response_model=list[ArtistOut])
async def list_artists(
    response: Response,
    q: str = "",
    category: str = Query("", description="Category slug, e.g. music-director, singer, hero"),
    sort: str = "name",
    params: PageParams = Depends(page_params),
    _: User = Depends(catalog_admin),
    db: AsyncSession = Depends(get_db),
):
    stmt = apply_sort(movie_repository.artists_filtered(q, category), sort, movie_repository.ARTIST_SORTS, "name")
    return await movie_service.artists_out(db, await paginate(db, stmt, params, response))


@router.post("/artists", response_model=ArtistOut, status_code=201)
async def create_artist(body: ArtistIn, _: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    a = Artist(**body.model_dump())
    db.add(a)
    await db.commit()
    return a


@router.put("/artists/{artist_id}", response_model=ArtistOut)
async def update_artist(artist_id: str, body: ArtistIn, _: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    a = await db.get(Artist, artist_id)
    if a is None:
        raise NotFoundError("Artist not found")
    for field, value in body.model_dump().items():
        setattr(a, field, value)
    await db.commit()
    return a


@router.delete("/artists/{artist_id}", status_code=204)
async def delete_artist(artist_id: str, _: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    a = await db.get(Artist, artist_id)
    if a is None:
        raise NotFoundError("Artist not found")
    await db.delete(a)
    await db.commit()


# ============================================================ Genres & moods
async def _set_mood_genres(db: AsyncSession, mood: Genre, genre_ids: list[str]) -> None:
    await db.execute(delete(MoodGenre).where(MoodGenre.mood_id == mood.id))
    if mood.is_mood:
        valid = set((await db.execute(select(Genre.id).where(Genre.id.in_(genre_ids), Genre.is_mood.is_(False)))).scalars())
        for gid in genre_ids:
            if gid in valid:
                db.add(MoodGenre(mood_id=mood.id, genre_id=gid))


@router.post("/genres", response_model=GenreOut, status_code=201)
async def create_genre(body: GenreIn, _: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    if await db.scalar(select(func.count()).select_from(Genre).where(func.lower(Genre.name) == body.name.lower())):
        raise ConflictError("A genre with this name already exists")
    g = Genre(name=body.name.strip(), color_value=body.color_value, is_mood=body.is_mood, sort_order=body.sort_order)
    db.add(g)
    await db.flush()
    await _set_mood_genres(db, g, body.includes_genre_ids)
    await db.commit()
    return await genre_to_out(db, g)


@router.put("/genres/{genre_id}", response_model=GenreOut)
async def update_genre(genre_id: str, body: GenreIn, _: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    g = await db.get(Genre, genre_id)
    if g is None:
        raise NotFoundError("Genre not found")
    old_name = g.name
    g.name, g.color_value, g.is_mood, g.sort_order = body.name.strip(), body.color_value, body.is_mood, body.sort_order
    if old_name != g.name:  # keep tracks pointing at the renamed genre
        for t in (await db.execute(select(Track).where(Track.genre == old_name))).scalars():
            t.genre = g.name
    await _set_mood_genres(db, g, body.includes_genre_ids)
    await db.commit()
    return await genre_to_out(db, g)


@router.delete("/genres/{genre_id}", status_code=204)
async def delete_genre(genre_id: str, _: User = Depends(catalog_admin), db: AsyncSession = Depends(get_db)):
    g = await db.get(Genre, genre_id)
    if g is None:
        raise NotFoundError("Genre not found")
    await db.execute(delete(MoodGenre).where((MoodGenre.mood_id == genre_id) | (MoodGenre.genre_id == genre_id)))
    await db.delete(g)
    await db.commit()


# ============================================================ Users
@router.get("/users", response_model=list[UserOut])
async def list_users(
    response: Response,
    q: str = Query("", description="Name, email or phone"),
    role: str = "",
    super_admin_id: str = "",
    status: str = Query("", pattern="^(|active|banned|suspended)$"),
    joined_from: datetime | None = None,
    joined_to: datetime | None = None,
    sort: str = "-created_at",
    params: PageParams = Depends(page_params),
    _: User = Depends(users_admin),
    db: AsyncSession = Depends(get_db),
):
    stmt = user_repository.filtered(q, role, super_admin_id, status, joined_from, joined_to)
    stmt = apply_sort(stmt, sort, user_repository.USER_SORTS, "-created_at")
    return await paginate(db, stmt, params, response)


async def _target_user(db: AsyncSession, admin: User, user_id: str) -> User:
    if user_id == admin.id:
        raise BadRequestError("You cannot change your own account here")
    user = await user_repository.get(db, user_id)
    if user is None:
        raise NotFoundError("User not found")
    sa = await super_admin_repository.get_by_user_id(db, user.id)
    if sa is not None and sa.is_primary:
        raise BadRequestError("The main Super Admin cannot be changed here")
    return user


@router.get("/users/{user_id}", response_model=UserDetailOut)
async def user_detail(user_id: str, _: User = Depends(users_admin), db: AsyncSession = Depends(get_db)):
    """View activity: streams, likes, playlists and the latest actions."""
    user = await db.get(User, user_id)
    if user is None:
        raise NotFoundError("User not found")

    async def count(model, *where):
        return await db.scalar(select(func.count()).select_from(model).where(*where)) or 0

    activity = (
        await db.execute(select(ActivityLog).where(ActivityLog.user_id == user_id).order_by(ActivityLog.created_at.desc()).limit(20))
    ).scalars().all()
    return UserDetailOut(
        user=UserOut.model_validate(user),
        total_streams=await count(PlayHistory, PlayHistory.user_id == user_id),
        liked_count=await count(LikedSong, LikedSong.user_id == user_id),
        playlist_count=await count(Playlist, Playlist.owner_id == user_id),
        recent_activity=[ActivityOut.model_validate(a) for a in activity],
    )


@router.get("/users/{user_id}/logins", response_model=list[LoginAttemptOut])
async def user_logins(user_id: str, limit: int = Query(50, ge=1, le=200), _: User = Depends(users_admin), db: AsyncSession = Depends(get_db)):
    """Sign-ins and failed attempts for a user (newest first)."""
    if await user_repository.get(db, user_id) is None:
        raise NotFoundError("User not found")
    return await user_repository.login_history(db, user_id, limit)


@router.patch("/users/{user_id}/ban", response_model=UserOut)
async def ban_user(user_id: str, body: BanIn | None = None, admin: User = Depends(users_admin), db: AsyncSession = Depends(get_db)):
    user = await _target_user(db, admin, user_id)
    user.is_banned = (not user.is_banned) if body is None or body.banned is None else body.banned
    if user.is_banned:
        await tokens.revoke_all(db, user.id)  # log out every device
    await log_activity(db, admin.id, f'{"Banned" if user.is_banned else "Unbanned"} {user.email}')
    await db.commit()
    return user


@router.patch("/users/{user_id}/suspend", response_model=UserOut)
async def suspend_user(user_id: str, body: SuspendIn | None = None, admin: User = Depends(users_admin), db: AsyncSession = Depends(get_db)):
    user = await _target_user(db, admin, user_id)
    user.is_suspended = (not user.is_suspended) if body is None or body.suspended is None else body.suspended
    if user.is_suspended:
        await tokens.revoke_all(db, user.id)
    await log_activity(db, admin.id, f'{"Suspended" if user.is_suspended else "Unsuspended"} {user.email}')
    await db.commit()
    return user


@router.patch("/users/{user_id}/role", response_model=UserOut)
async def set_role(user_id: str, body: RoleIn, admin: User = Depends(users_admin), db: AsyncSession = Depends(get_db)):
    user = await _target_user(db, admin, user_id)
    sa = await super_admin_repository.get_by_user_id(db, user.id)
    if body.role == "admin":
        # Only the main Super Admin may create new Super Admins.
        me = await super_admin_repository.get_by_user_id(db, admin.id)
        if me is None or not me.is_primary:
            raise ForbiddenError("Only the main Super Admin can make someone a Super Admin")
        await make_super_admin(db, user, created_by=me.id)
    elif sa is not None:
        await remove_super_admin(db, sa, new_role=body.role)
    else:
        user.role = body.role
    await log_activity(db, admin.id, f"Set {user.email} role to {body.role}")
    await db.commit()
    return user


@router.patch("/users/{user_id}/super-admin", response_model=UserOut)
async def assign_super_admin(
    user_id: str, body: AssignSuperAdminIn, admin: User = Depends(users_admin), db: AsyncSession = Depends(get_db)
):
    """Link a user to a different Super Admin."""
    user = await _target_user(db, admin, user_id)
    if user.role == "admin":
        raise BadRequestError("Super Admins are not linked to another Super Admin")
    target = await super_admin_repository.get(db, body.super_admin_id)
    if target is None:
        raise NotFoundError("Super Admin not found")
    user.super_admin_id = target.id
    await log_activity(db, admin.id, f"Linked {user.email} to Super Admin {target.display_name or target.id}")
    await db.commit()
    return user


@router.delete("/users/{user_id}", status_code=204)
async def delete_user(user_id: str, admin: User = Depends(users_admin), db: AsyncSession = Depends(get_db)):
    user = await _target_user(db, admin, user_id)
    email = user.email
    sa = await super_admin_repository.get_by_user_id(db, user.id)
    if sa is not None:  # move that admin's users to the main Super Admin first
        await remove_super_admin(db, sa)
    await db.delete(user)
    await log_activity(db, admin.id, f"Deleted account {email}")
    await db.commit()


# ============================================================ Reports & scan logs
@router.get("/reports", response_model=list[ReportOut])
async def list_reports(
    response: Response,
    status: str = "",
    type: str = "",
    track_id: str = "",
    created_from: datetime | None = None,
    created_to: datetime | None = None,
    params: PageParams = Depends(page_params),
    _: User = Depends(require_moderator),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Report).order_by(Report.created_at.desc())
    if status:
        stmt = stmt.where(Report.status == status)
    if type:
        stmt = stmt.where(Report.type == type)
    if track_id:
        stmt = stmt.where(Report.track_id == track_id)
    if created_from is not None:
        stmt = stmt.where(Report.created_at >= created_from)
    if created_to is not None:
        stmt = stmt.where(Report.created_at <= created_to)
    return await paginate(db, stmt, params, response)


@router.patch("/reports/{report_id}", response_model=ReportOut)
async def set_report_status(
    report_id: str, body: ReportStatusIn, mod: User = Depends(require_moderator), db: AsyncSession = Depends(get_db)
):
    report = await db.get(Report, report_id)
    if report is None:
        raise NotFoundError("Report not found")
    report.status = body.status
    report.resolved_by = mod.id if body.status != "open" else None
    await log_activity(db, mod.id, f'Marked report on "{report.track_title}" as {body.status}')
    await db.commit()
    return report


@router.get("/scan-logs", response_model=list[ScanLogOut])
async def list_scan_logs(
    response: Response,
    result: str = "",
    scan_type: str = "",
    track_id: str = "",
    params: PageParams = Depends(page_params),
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(ScanLog).order_by(ScanLog.created_at.desc())
    if result:
        stmt = stmt.where(ScanLog.result == result)
    if scan_type:
        stmt = stmt.where(ScanLog.scan_type == scan_type)
    if track_id:
        stmt = stmt.where(ScanLog.track_id == track_id)
    return await paginate(db, stmt, params, response)
