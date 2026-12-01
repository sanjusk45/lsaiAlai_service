"""8D spatial audio: re-streams a song through FFmpeg so the sound slowly
orbits around the listener (left -> right -> left) with a little room depth.

Nothing is stored: FFmpeg reads the source, applies the filters and the
MP3 it writes is sent to the player as it is produced.

    apulsator=mode=sine:hz=<speed>:amount=0.85   stereo orbit
    aecho=0.8:0.88:60:0.25                        spatial depth
"""

from __future__ import annotations

import asyncio
import logging
import shutil
import subprocess
from collections.abc import AsyncIterator
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote, urlparse

from ..core.config import get_settings

log = logging.getLogger("soundwave.8d")

# Orbit presets used by the app (one full circle every N seconds).
SPEEDS_HZ = {"slow": 1 / 12, "normal": 1 / 8, "fast": 1 / 4}
MIN_HZ, MAX_HZ = 0.02, 2.0

# Only these sources can be streamed (stops the endpoint being used to fetch
# arbitrary URLs from the server's network).
_ALLOWED_HOST_SUFFIXES = ("saavncdn.com", "jiosaavn.com")


class SpatialAudioError(ValueError):
    """Bad or not-allowed input (shown to the client as 400)."""


@lru_cache
def ffmpeg_path() -> str:
    """System FFmpeg if installed, otherwise the copy bundled with imageio-ffmpeg."""
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as e:  # pragma: no cover - depends on the machine
        raise RuntimeError("FFmpeg not found. Install FFmpeg or `pip install imageio-ffmpeg`.") from e


def resolve_source(url: str) -> str:
    """Turn the requested URL into something FFmpeg may read: a JioSaavn CDN
    URL, a file in our Supabase bucket, or a local upload under MEDIA_DIR."""
    settings = get_settings()
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise SpatialAudioError("url must be an http(s) audio link")
    host = parsed.hostname.lower()

    # Our own uploads (no Supabase): read the file directly.
    own = urlparse(settings.PUBLIC_BASE_URL)
    if host == (own.hostname or "").lower() and parsed.path.startswith("/media/"):
        media = Path(settings.MEDIA_DIR).resolve()
        target = (media / unquote(parsed.path[len("/media/"):])).resolve()
        if media not in target.parents or not target.is_file():
            raise SpatialAudioError("Audio file not found")
        return str(target)

    if settings.supabase_enabled:
        supa = (urlparse(settings.SUPABASE_URL).hostname or "").lower()
        if host == supa and "/storage/v1/object/public/" in parsed.path:
            return url

    if any(host == s or host.endswith("." + s) for s in _ALLOWED_HOST_SUFFIXES):
        return url
    raise SpatialAudioError("This audio source is not allowed for 8D streaming")


def parse_speed(speed: str | float | None) -> float:
    """``speed`` is a preset (slow / normal / fast) or a rate in Hz."""
    if speed is None or speed == "":
        return SPEEDS_HZ["normal"]
    if isinstance(speed, str) and speed.lower() in SPEEDS_HZ:
        return SPEEDS_HZ[speed.lower()]
    try:
        hz = float(speed)
    except (TypeError, ValueError):
        raise SpatialAudioError("speed must be slow, normal, fast or a number in Hz")
    if not MIN_HZ <= hz <= MAX_HZ:
        raise SpatialAudioError(f"speed must be between {MIN_HZ} and {MAX_HZ} Hz")
    return hz


def build_command(source: str, hz: float, start: float = 0.0, bitrate: str = "192k") -> list[str]:
    afilter = f"apulsator=mode=sine:hz={hz:.5f}:amount=0.85,aecho=0.8:0.88:60:0.25"
    cmd = [ffmpeg_path(), "-nostdin", "-hide_banner", "-loglevel", "error"]
    if start > 0:
        cmd += ["-ss", f"{start:.2f}"]  # fast seek before opening the input
    if source.startswith("http"):
        cmd += ["-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "4"]
    cmd += ["-i", source, "-vn", "-af", afilter, "-ac", "2", "-ar", "44100", "-c:a", "libmp3lame", "-b:a", bitrate, "-f", "mp3", "pipe:1"]
    return cmd


async def stream_8d(source: str, hz: float, start: float = 0.0, chunk: int = 32 * 1024) -> AsyncIterator[bytes]:
    """Yields MP3 bytes while FFmpeg works; stops FFmpeg when the player
    disconnects (skip, pause for long, 8D turned off)."""
    # A plain subprocess read from a worker thread: asyncio subprocesses don't
    # work on Windows' selector event loop (used by `uvicorn --reload`).
    proc = subprocess.Popen(build_command(source, hz, start), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    sent = 0
    try:
        assert proc.stdout is not None
        while True:
            data = await asyncio.to_thread(proc.stdout.read1, chunk)
            if not data:
                break
            sent += len(data)
            yield data
    finally:
        if proc.poll() is None:
            proc.kill()
        await asyncio.to_thread(proc.wait)
        if sent == 0 and proc.stderr is not None:
            err = (await asyncio.to_thread(proc.stderr.read)).decode(errors="ignore").strip()
            if err:
                log.warning("8D stream produced no audio: %s", err[:300])
