"""Audio processing endpoints (8D spatial audio)."""

import asyncio

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from ..exceptions import BadRequestError
from ..services import beat_detect, spatial_audio

router = APIRouter(prefix="/api/audio", tags=["Audio"])

_URL = Query(..., min_length=8, description="Song audio URL (JioSaavn CDN, Supabase bucket or /media upload)")
_SPEED = Query("normal", description="slow (12 s per side), normal (8 s), fast (4 s), or a rate in Hz")
_SYNC = Query(False, description="Change sides on the song's beat")


async def _orbit(url: str, speed: str, beat_sync: bool):
    """Returns (source, hz, beat offset, beat or None)."""
    try:
        source = spatial_audio.resolve_source(url)
        hz = spatial_audio.parse_speed(speed)
    except spatial_audio.SpatialAudioError as e:
        raise BadRequestError(str(e))
    beat = None
    if beat_sync:
        beat = await asyncio.to_thread(beat_detect.find_beat, spatial_audio.ffmpeg_path(), source)
    hz, offset = spatial_audio.sync_to_beat(hz, beat)
    return source, hz, offset, beat


@router.get("/stream-8d", response_class=StreamingResponse)
async def stream_8d(
    url: str = _URL,
    speed: str = _SPEED,
    start: float = Query(0, ge=0, le=6 * 3600, description="Start from this second (resume where the player was)"),
    punch: str = Query("medium", description="Heavy beats in both ears: off, soft, medium or heavy"),
    vocal_center: bool = Query(False, description="Keep the voice in the middle; only the music orbits"),
    surround: bool = Query(False, description="360: the sound also moves in front of and behind the listener"),
    beat_sync: bool = _SYNC,
):
    """Streams the song as MP3 with an 8D orbit (FFmpeg), processed live; no
    copy is stored."""
    try:
        punch = spatial_audio.parse_punch(punch)
    except spatial_audio.SpatialAudioError as e:
        raise BadRequestError(str(e))
    source, hz, offset, _ = await _orbit(url, speed, beat_sync)
    fx = spatial_audio.Effects(hz=hz, punch=punch, vocal_center=vocal_center, surround=surround, beat_offset=offset)
    return StreamingResponse(
        spatial_audio.stream_8d(source, fx, start),
        media_type="audio/mpeg",
        headers={"Cache-Control": "no-store", "X-8D-Orbit-Hz": f"{hz:.4f}"},
    )


@router.get("/8d-orbit")
async def orbit_info(url: str = _URL, speed: str = _SPEED, beat_sync: bool = _SYNC):
    """How the sound will move in ``stream-8d`` with the same options, so the
    app can draw it: ``turn = (seconds - beat_offset) * hz``."""
    _, hz, offset, beat = await _orbit(url, speed, beat_sync)
    return {"hz": hz, "beat_offset": offset, "bpm": beat.bpm if beat else None}
