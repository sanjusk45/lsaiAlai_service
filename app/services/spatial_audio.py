"""8D spatial audio: re-streams a song through FFmpeg so the sound slowly
orbits around the listener (left -> right -> left) with a little room depth.
On heavy beats the bass punches through both ears at once.

Nothing is stored: FFmpeg reads the source, applies the filters and the
MP3 it writes is sent to the player as it is produced.

    song -+- apulsator (orbit) + aecho (depth) -------------+- mix - limiter
          +- bass only, gated to heavy beats, both ears ----+

See ``build_filter``.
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

# Orbit presets used by the app: seconds on each side (4 = 4 s left + 4 s right).
SIDE_SECONDS = {"slow": 12, "normal": 8, "fast": 4}
# A full left + right cycle takes twice that.
SPEEDS_HZ = {name: 1 / (2 * seconds) for name, seconds in SIDE_SECONDS.items()}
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


# Bass level (dB) at which a beat counts as "heavy" and is heard in both ears.
# Lower (-18) = more beats punch through; higher (-10) = only the biggest drops.
BEAT_THRESHOLD_DB = -14
# Loudness of the two-ear punch (0 = off).
BEAT_LEVEL = 0.85


def build_filter(hz: float) -> str:
    """FFmpeg ``-filter_complex`` graph; its output is labelled ``[out]``."""
    gate = BEAT_THRESHOLD_DB
    return (
        # Mono songs become stereo first, or there would be no left/right.
        "[0:a:0]aformat=channel_layouts=stereo,asplit=2[song][bass];"
        # Orbit: amount=1 cuts the far ear completely at each end.
        f"[song]apulsator=mode=sine:hz={hz:.5f}:amount=1:offset_l=0:offset_r=0.5,"
        "aecho=0.8:0.88:60:0.25[orbit];"
        # Beats: kick/bass only, the same signal in both ears. The gate is
        # silent below the threshold and opens within 5 ms on a heavy beat.
        f"[bass]pan=stereo|c0=0.5*c0+0.5*c1|c1=0.5*c0+0.5*c1,lowpass=f=220,"
        f"compand=attacks=0.005:decays=0.12:points=-80/-90|{gate - 8}/-90|{gate}/{gate}|0/0,"
        f"volume={BEAT_LEVEL}[punch];"
        # The limiter stops orbit + punch from distorting.
        "[orbit][punch]amix=inputs=2:duration=first:normalize=0,"
        "alimiter=limit=0.95:attack=2:release=60:level=0[out]"
    )


def build_command(source: str, hz: float, start: float = 0.0, bitrate: str = "192k") -> list[str]:
    cmd = [ffmpeg_path(), "-nostdin", "-hide_banner", "-loglevel", "error"]
    if start > 0:
        cmd += ["-ss", f"{start:.2f}"]  # fast seek before opening the input
    if source.startswith("http"):
        cmd += ["-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "4"]
    cmd += ["-i", source, "-filter_complex", build_filter(hz), "-map", "[out]", "-ac", "2", "-ar", "44100", "-c:a", "libmp3lame", "-b:a", bitrate, "-f", "mp3", "pipe:1"]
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
