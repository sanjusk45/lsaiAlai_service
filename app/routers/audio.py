"""Audio processing endpoints (8D spatial audio)."""

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from ..exceptions import BadRequestError
from ..services import spatial_audio

router = APIRouter(prefix="/api/audio", tags=["Audio"])


@router.get("/stream-8d", response_class=StreamingResponse)
async def stream_8d(
    url: str = Query(..., min_length=8, description="Song audio URL (JioSaavn CDN, Supabase bucket or /media upload)"),
    speed: str = Query("normal", description="slow (12 s per side), normal (8 s), fast (4 s), or a rate in Hz"),
    start: float = Query(0, ge=0, le=6 * 3600, description="Start from this second (resume where the player was)"),
):
    """Streams the song as MP3 with an 8D orbit, plus a two-ear punch on heavy
    beats (FFmpeg), processed live; no copy is stored."""
    try:
        source = spatial_audio.resolve_source(url)
        hz = spatial_audio.parse_speed(speed)
    except spatial_audio.SpatialAudioError as e:
        raise BadRequestError(str(e))
    return StreamingResponse(
        spatial_audio.stream_8d(source, hz, start),
        media_type="audio/mpeg",
        headers={"Cache-Control": "no-store", "X-8D-Orbit-Hz": f"{hz:.4f}"},
    )
