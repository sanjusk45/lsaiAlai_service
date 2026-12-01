"""Your Library, Playlist view/edit, Follow, Download, History and Settings.
All endpoints need a logged-in user."""

from fastapi import APIRouter, Body, Depends, Query, Response
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..dependencies import get_current_user, get_db
from ..exceptions import ConflictError, NotFoundError
from ..models import Artist, Download, SavedPlaylist, FollowedArtist, LikedSong, PlayHistory, Playlist, PlaylistSong, User, UserSettings
from ..repositories import playlist_repository
from ..schemas import (
    AddSongIn,
    FollowedArtistOut,
    FollowIn,
    PlaylistCreateIn,
    PlaylistOut,
    PlaylistUpdateIn,
    ReorderIn,
    SettingsIn,
    SettingsOut,
    ToggleOut,
    TrackOut,
    TrackRef,
)
from ..services.common import log_activity, playlist_to_out, resolve_track, snapshot_to_out
from ..utils.pagination import PageParams, page_params, paginate, paginate_list

router = APIRouter(prefix="/api/library", tags=["Library"])


# ---------------- Liked songs ----------------
def _matches(snapshot, q: str) -> bool:
    q = q.lower()
    return q in snapshot.title.lower() or q in snapshot.artist.lower() or q in snapshot.album.lower()


@router.get("/likes", response_model=list[TrackOut])
async def list_likes(
    response: Response,
    q: str = "",
    source: str = Query("", pattern="^(|JioSaavn|Admin Supabase)$"),
    params: PageParams = Depends(page_params),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Liked songs, newest first. Filter by text and source."""
    rows = list((await db.execute(select(LikedSong).where(LikedSong.user_id == user.id).order_by(LikedSong.created_at.desc()))).scalars())
    rows = [r for r in rows if (not q or _matches(r, q)) and (not source or snapshot_to_out(r).source == source)]
    return [snapshot_to_out(r) for r in paginate_list(rows, params, response)]


@router.get("/likes/ids", response_model=list[str])
async def liked_ids(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Just the ids, so the app can colour every heart in one call."""
    return list((await db.execute(select(LikedSong.track_id).where(LikedSong.user_id == user.id))).scalars())


@router.post("/likes/{track_id}", response_model=ToggleOut)
async def toggle_like(
    track_id: str,
    ref: TrackRef | None = Body(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Toggle. For JioSaavn songs, send the song's fields in the body to skip a lookup."""
    existing = (
        await db.execute(select(LikedSong).where(LikedSong.user_id == user.id, LikedSong.track_id == track_id))
    ).scalar_one_or_none()
    if existing:
        await db.delete(existing)
        await db.commit()
        return ToggleOut(track_id=track_id, active=False)
    snap = await resolve_track(db, track_id, ref)
    db.add(LikedSong(user_id=user.id, **snap))
    await log_activity(db, user.id, f'Liked "{snap["title"]}"')
    await db.commit()
    return ToggleOut(track_id=track_id, active=True)


# ---------------- Playlists ----------------
async def _own_playlist(db: AsyncSession, user: User, playlist_id: str) -> Playlist:
    p = await playlist_repository.get_with_songs(db, playlist_id)
    if p is None or p.owner_id != user.id:
        raise NotFoundError("Playlist not found")
    return p


@router.get("/playlists", response_model=list[PlaylistOut])
async def list_playlists(
    response: Response,
    q: str = "",
    params: PageParams = Depends(page_params),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = await playlist_repository.list_owned(db, user.id)
    rows = [p for p in rows if not q or q.lower() in p.title.lower()]
    return [playlist_to_out(p, with_songs=False) for p in paginate_list(rows, params, response)]


@router.post("/playlists", response_model=PlaylistOut, status_code=201)
async def create_playlist(body: PlaylistCreateIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    p = Playlist(owner_id=user.id, title=body.title.strip(), description=body.description, cover_url=body.cover_url)
    p.songs = []
    p.featured = None
    db.add(p)
    await log_activity(db, user.id, f'Created playlist "{p.title}"')
    await db.commit()
    return playlist_to_out(p)


@router.get("/playlists/{playlist_id}", response_model=PlaylistOut)
async def get_playlist(playlist_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return playlist_to_out(await _own_playlist(db, user, playlist_id))


@router.patch("/playlists/{playlist_id}", response_model=PlaylistOut)
async def update_playlist(
    playlist_id: str, body: PlaylistUpdateIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    """Rename / change cover / description."""
    p = await _own_playlist(db, user, playlist_id)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(p, field, value.strip() if isinstance(value, str) else value)
    await db.commit()
    return playlist_to_out(p)


@router.delete("/playlists/{playlist_id}", status_code=204)
async def delete_playlist(playlist_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    p = await _own_playlist(db, user, playlist_id)
    await db.delete(p)
    await log_activity(db, user.id, f'Deleted playlist "{p.title}"')
    await db.commit()


@router.post("/playlists/{playlist_id}/songs", response_model=PlaylistOut)
async def add_song(playlist_id: str, body: AddSongIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    p = await _own_playlist(db, user, playlist_id)
    if any(s.track_id == body.track_id for s in p.songs):
        raise ConflictError("Song is already in this playlist")
    snap = await resolve_track(db, body.track_id, body)
    p.songs.append(PlaylistSong(position=len(p.songs), **snap))
    if not p.cover_url:
        p.cover_url = snap["cover_url"]
    await db.commit()
    return playlist_to_out(p)


@router.delete("/playlists/{playlist_id}/songs/{track_id}", response_model=PlaylistOut)
async def remove_song(playlist_id: str, track_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    p = await _own_playlist(db, user, playlist_id)
    p.songs = [s for s in p.songs if s.track_id != track_id]
    for i, s in enumerate(p.songs):
        s.position = i
    await db.commit()
    return playlist_to_out(p)


@router.put("/playlists/{playlist_id}/order", response_model=PlaylistOut)
async def reorder_songs(playlist_id: str, body: ReorderIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    p = await _own_playlist(db, user, playlist_id)
    order = {tid: i for i, tid in enumerate(body.track_ids)}
    for s in p.songs:
        s.position = order.get(s.track_id, len(order) + s.position)
    p.songs.sort(key=lambda s: s.position)
    for i, s in enumerate(p.songs):
        s.position = i
    await db.commit()
    return playlist_to_out(p)


# ---------------- Saved (official) playlists ----------------
@router.get("/saved-playlists", response_model=list[PlaylistOut])
async def list_saved_playlists(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Official / featured playlists the user added to their library."""
    return [playlist_to_out(p, with_songs=False) for p in await playlist_repository.list_saved(db, user.id)]


@router.post("/saved-playlists/{playlist_id}", response_model=ToggleOut)
async def toggle_saved_playlist(playlist_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Save / unsave an official playlist."""
    existing = await playlist_repository.get_saved(db, user.id, playlist_id)
    if existing:
        await db.delete(existing)
        await db.commit()
        return ToggleOut(track_id=playlist_id, active=False)
    p = await playlist_repository.get_official(db, playlist_id)
    if p is None:
        raise NotFoundError("Playlist not found")
    db.add(SavedPlaylist(user_id=user.id, playlist_id=p.id))
    await log_activity(db, user.id, f'Saved playlist "{p.title}"')
    await db.commit()
    return ToggleOut(track_id=playlist_id, active=True)


# ---------------- Followed artists ----------------
@router.get("/follows", response_model=list[FollowedArtistOut])
async def list_follows(
    response: Response,
    q: str = "",
    params: PageParams = Depends(page_params),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(FollowedArtist).where(FollowedArtist.user_id == user.id).order_by(FollowedArtist.created_at.desc())
    if q:
        stmt = stmt.where(FollowedArtist.name.ilike(f"%{q}%"))
    return await paginate(db, stmt, params, response)


@router.post("/follows/{artist_id}", response_model=ToggleOut)
async def toggle_follow(
    artist_id: str,
    body: FollowIn | None = Body(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Toggle follow for one of our artists (ar_...) or a JioSaavn artist (saavn_...)."""
    existing = (
        await db.execute(select(FollowedArtist).where(FollowedArtist.user_id == user.id, FollowedArtist.artist_id == artist_id))
    ).scalar_one_or_none()
    if existing:
        await db.delete(existing)
        await db.commit()
        return ToggleOut(track_id=artist_id, active=False)
    name, photo = (body.name, body.photo_url) if body else ("", "")
    if not artist_id.startswith("saavn_"):
        artist = await db.get(Artist, artist_id)
        if artist is None:
            raise NotFoundError("Artist not found")
        name, photo = artist.name, artist.photo_url
    db.add(FollowedArtist(user_id=user.id, artist_id=artist_id, name=name, photo_url=photo))
    await log_activity(db, user.id, f"Followed {name or artist_id}")
    await db.commit()
    return ToggleOut(track_id=artist_id, active=True)


# ---------------- Downloads ----------------
@router.get("/downloads", response_model=list[TrackOut])
async def list_downloads(
    response: Response,
    q: str = "",
    params: PageParams = Depends(page_params),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    rows = list((await db.execute(select(Download).where(Download.user_id == user.id).order_by(Download.created_at.desc()))).scalars())
    rows = [r for r in rows if not q or _matches(r, q)]
    return [snapshot_to_out(r) for r in paginate_list(rows, params, response)]


@router.post("/downloads/{track_id}", response_model=ToggleOut)
async def toggle_download(
    track_id: str,
    ref: TrackRef | None = Body(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Marks a song for offline listening; the app stores the audio file itself."""
    existing = (
        await db.execute(select(Download).where(Download.user_id == user.id, Download.track_id == track_id))
    ).scalar_one_or_none()
    if existing:
        await db.delete(existing)
        await db.commit()
        return ToggleOut(track_id=track_id, active=False)
    snap = await resolve_track(db, track_id, ref)
    db.add(Download(user_id=user.id, **snap))
    await db.commit()
    return ToggleOut(track_id=track_id, active=True)


# ---------------- History ----------------
@router.get("/history", response_model=list[TrackOut])
async def recently_played(
    limit: int = Query(20, ge=1, le=100), user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    rows = (
        await db.execute(select(PlayHistory).where(PlayHistory.user_id == user.id).order_by(PlayHistory.played_at.desc()).limit(limit * 3))
    ).scalars()
    out: list[TrackOut] = []
    seen: set[str] = set()
    for r in rows:
        if r.track_id in seen:
            continue
        seen.add(r.track_id)
        out.append(snapshot_to_out(r))
        if len(out) >= limit:
            break
    return out


@router.delete("/history", status_code=204)
async def clear_history(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await db.execute(delete(PlayHistory).where(PlayHistory.user_id == user.id))
    await db.commit()


# ---------------- Settings ----------------
async def _settings(db: AsyncSession, user: User) -> UserSettings:
    s = await db.get(UserSettings, user.id)
    if s is None:
        s = UserSettings(user_id=user.id)
        db.add(s)
        await db.flush()
    return s


@router.get("/settings", response_model=SettingsOut)
async def get_settings_(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    s = await _settings(db, user)
    await db.commit()
    return s


@router.put("/settings", response_model=SettingsOut)
async def update_settings(body: SettingsIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Audio quality (low/normal/high), Wi-Fi only downloads, explicit content, notifications, volume."""
    s = await _settings(db, user)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(s, field, value)
    await db.commit()
    await db.refresh(s)
    return s


# ---------------- Profile stats ----------------
@router.get("/stats")
async def profile_stats(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Counts shown on the Profile screen."""

    async def count(model, *where):
        return await db.scalar(select(func.count()).select_from(model).where(*where)) or 0

    return {
        "playlists": await count(Playlist, Playlist.owner_id == user.id),
        "liked_songs": await count(LikedSong, LikedSong.user_id == user.id),
        "following": await count(FollowedArtist, FollowedArtist.user_id == user.id),
        "downloads": await count(Download, Download.user_id == user.id),
        "saved_playlists": await count(SavedPlaylist, SavedPlaylist.user_id == user.id),
    }
