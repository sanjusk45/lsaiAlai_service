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
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote, urlparse

from ..core.config import get_settings
from .beat_detect import Beat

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


# Two-ear punch on heavy beats: (bass level in dB that counts as heavy, loudness).
# A lower threshold lets more beats through.
PUNCH_LEVELS = {"off": None, "soft": (-10, 0.5), "medium": (-14, 0.85), "heavy": (-18, 1.1)}


@dataclass(frozen=True)
class Effects:
    """What the listener picked in the app's 8D panel."""

    hz: float = SPEEDS_HZ["normal"]
    punch: str = "medium"
    vocal_center: bool = False  # the voice stays in the middle, the music orbits
    surround: bool = False  # 360: also moves in front of / behind the listener
    beat_offset: float = 0.0  # second of the song where the sound crosses over


def parse_punch(punch: str) -> str:
    if punch.lower() not in PUNCH_LEVELS:
        raise SpatialAudioError("punch must be off, soft, medium or heavy")
    return punch.lower()


def sync_to_beat(hz: float, beat: Beat | None) -> tuple[float, float]:
    """Nudges the orbit so the sound changes sides on a beat, every whole
    number of 4-beat bars. Returns (hz, beat_offset)."""
    if beat is None:
        return hz, 0.0
    bar = 4 * 60 / beat.bpm
    bars = max(1, round(1 / (2 * hz) / bar))
    return 1 / (2 * bars * bar), beat.offset


def build_filter(fx: Effects, start: float = 0.0) -> str:
    """FFmpeg ``-filter_complex`` graph; its output is labelled ``[out]``.

    The position on the orbit depends only on the song time, so seeking or
    changing a setting doesn't make the sound jump, and the app can draw it:
    turn = (seconds - beat_offset) * hz; 0 = middle, 0.25 = left, 0.75 = right.
    """
    turn = (start - fx.beat_offset) * fx.hz

    def swing(left: float, right: float, amount: float = 1) -> str:
        return (
            f"apulsator=mode=sine:hz={fx.hz:.6f}:amount={amount}"
            f":offset_l={(turn + left) % 1:.5f}:offset_r={(turn + right) % 1:.5f}"
        )

    both_ears = "pan=stereo|c0=0.5*c0+0.5*c1|c1=0.5*c0+0.5*c1"
    punch = PUNCH_LEVELS[fx.punch]
    # Mono songs become stereo first, or there would be no left/right.
    g = ["[0:a:0]aformat=channel_layouts=stereo" + (",asplit=2[music][bass]" if punch else "[music]")]
    mix = ["[orbit]"]

    if fx.vocal_center:
        # Voices sit in the middle of a mix, in the voice band: keep that part
        # still and orbit everything else.
        g += [
            "[music]acrossover=split=250 4500:order=4th[low][mid][high]",
            "[mid]asplit=2[mid1][mid2]",
            f"[mid1]{both_ears},volume=0.8[voice]",
            "[mid2]pan=stereo|c0=0.5*c0-0.5*c1|c1=0.5*c1-0.5*c0[sides]",
            "[low][high][sides]amix=inputs=3:duration=first:normalize=0[music2]",
        ]
        mix.append("[voice]")
    music = "[music2]" if fx.vocal_center else "[music]"

    if fx.surround:
        # In front the sound is clear, behind it is duller with more room;
        # fade between the two a quarter turn away from left/right.
        g += [
            f"{music}asplit=2[f][b]",
            f"[f]{swing(0.25, 0.25)}[front]",
            f"[b]lowpass=f=2000:poles=1,aecho=0.9:0.8:28:0.3,{swing(0.75, 0.75)}[back]",
            "[front][back]amix=inputs=2:duration=first:normalize=0[music3]",
        ]
        music = "[music3]"

    # Left/right. Normally the far ear is cut completely at each end; in 360
    # it keeps a little, as a real sound at your side would.
    g.append(f"{music}{swing(0, 0.5, 0.85 if fx.surround else 1)},aecho=0.8:0.88:60:0.25[orbit]")

    if punch:
        # Kick/bass only, the same in both ears. The gate is silent below the
        # threshold and opens within 5 ms on a heavy beat.
        gate, level = punch
        g.append(
            f"[bass]{both_ears},lowpass=f=220,"
            f"compand=attacks=0.005:decays=0.12:points=-80/-90|{gate - 8}/-90|{gate}/{gate}|0/0,"
            f"volume={level}[punch]"
        )
        mix.append("[punch]")

    # The limiter stops the layers from distorting when added together.
    limiter = "alimiter=limit=0.95:attack=2:release=60:level=0[out]"
    if len(mix) == 1:
        g.append(f"[orbit]{limiter}")
    else:
        g.append(f"{''.join(mix)}amix=inputs={len(mix)}:duration=first:normalize=0,{limiter}")
    return ";".join(g)


def build_command(source: str, fx: Effects, start: float = 0.0, bitrate: str = "192k") -> list[str]:
    cmd = [ffmpeg_path(), "-nostdin", "-hide_banner", "-loglevel", "error"]
    if start > 0:
        cmd += ["-ss", f"{start:.2f}"]  # fast seek before opening the input
    if source.startswith("http"):
        cmd += ["-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "4"]
    cmd += ["-i", source, "-filter_complex", build_filter(fx, start), "-map", "[out]", "-ac", "2", "-ar", "44100", "-c:a", "libmp3lame", "-b:a", bitrate, "-f", "mp3", "pipe:1"]
    return cmd


async def stream_8d(source: str, fx: Effects, start: float = 0.0, chunk: int = 32 * 1024) -> AsyncIterator[bytes]:
    """Yields MP3 bytes while FFmpeg works; stops FFmpeg when the player
    disconnects (skip, pause for long, 8D turned off)."""
    # A plain subprocess read from a worker thread: asyncio subprocesses don't
    # work on Windows' selector event loop (used by `uvicorn --reload`).
    proc = subprocess.Popen(build_command(source, fx, start), stdout=subprocess.PIPE, stderr=subprocess.PIPE)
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
