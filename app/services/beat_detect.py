"""Finds a song's tempo and where its beats fall, for 8D "Beat Sync".

FFmpeg decodes about a minute of the song to a low sample rate; the rest is
plain Python (no numpy), and the answer is cached per song.
"""

from __future__ import annotations

import array
import logging
import math
import subprocess
from collections import OrderedDict
from dataclasses import dataclass
from threading import Lock

log = logging.getLogger("soundwave.8d")

_RATE = 4000  # Hz: plenty for drums and bass
_HOP = 40  # samples per step
_STEPS = _RATE // _HOP  # 100 steps a second
_FROM, _LENGTH = 15, 60  # seconds: skip the intro
MIN_BPM, MAX_BPM = 70, 180
_MIN_HIT = 0.1  # quieter "hits" than this are just ripple in a held note
_MIN_CONFIDENCE = 1.8  # on-beat energy compared with the average


@dataclass(frozen=True)
class Beat:
    bpm: float
    offset: float  # second of one beat in the song
    confidence: float


_cache: OrderedDict[str, Beat | None] = OrderedDict()
_busy: dict[str, Lock] = {}  # songs being analysed right now
_lock = Lock()


def _decode(ffmpeg: str, source: str, start: int) -> array.array:
    cmd = [ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-ss", str(start), "-t", str(_LENGTH)]
    cmd += ["-i", source, "-vn", "-ac", "1", "-af", "lowpass=f=1500", "-ar", str(_RATE), "-f", "s16le", "pipe:1"]
    out = subprocess.run(cmd, capture_output=True, timeout=25).stdout
    pcm = array.array("h")
    pcm.frombytes(out[: len(out) // 2 * 2])
    return pcm


def _onsets(pcm: array.array) -> list[float]:
    """How sharply the loudness rises at each step (drum hits are peaks)."""
    levels = []
    for i in range(0, len(pcm) - _HOP, _HOP):
        energy = sum(v * v for v in pcm[i : i + _HOP]) / _HOP
        levels.append(math.log10(1 + energy / 1000))
    rises = [0.0] + [max(0.0, b - a) for a, b in zip(levels, levels[1:])]
    # Spread each hit over neighbouring steps so small timing errors still match.
    n = len(rises)
    return [rises[i] + 0.5 * (rises[i - 1] + rises[(i + 1) % n]) for i in range(n)]


def _train(onsets: list[float], period: float, phase: float) -> float:
    """Average onset strength on an evenly spaced row of beats."""
    total, count, t = 0.0, 0, phase
    while t < len(onsets) - 1:
        i = int(t)
        f = t - i
        total += onsets[i] * (1 - f) + onsets[i + 1] * f
        count += 1
        t += period
    return total / count if count else 0.0


def _best_phase(onsets: list[float], period: float) -> tuple[float, float]:
    return max((_train(onsets, period, p), float(p)) for p in range(int(period)))


def analyse(pcm: array.array, start: float = 0.0) -> Beat | None:
    onsets = _onsets(pcm)
    n = len(onsets)
    mean = sum(onsets) / n if n else 0.0
    if n < 10 * _STEPS or max(onsets) < _MIN_HIT:
        return None
    centred = [v - mean for v in onsets]

    def self_match(lag: int) -> float:
        return sum(a * b for a, b in zip(centred, centred[lag:])) / (n - lag)

    # Rough tempo: the lag at which the song best repeats itself, leaning a
    # little towards ~110 BPM so half or double tempo isn't picked.
    def score(lag: int) -> float:
        bpm = 60 * _STEPS / lag
        lean = math.exp(-0.5 * (math.log2(bpm / 110) / 0.9) ** 2)
        return (self_match(lag) + 0.5 * self_match(2 * lag) + 0.25 * self_match(4 * lag)) * lean

    rough = max(range(60 * _STEPS // MAX_BPM, 60 * _STEPS // MIN_BPM + 1), key=score)

    # Fine tempo: a 0.1% error would drift a quarter second by the song's end.
    best_score, best_phase, best_period = 0.0, 0.0, float(rough)
    for step, width in ((0.05, 1.5), (0.005, 0.06)):
        around = best_period
        for k in range(-round(width / step), round(width / step) + 1):
            period = around + k * step
            s, p = _best_phase(onsets, period)
            if s > best_score:
                best_score, best_phase, best_period = s, p, period

    confidence = best_score / mean
    if confidence < _MIN_CONFIDENCE:
        return None
    beat = best_period / _STEPS
    return Beat(round(60 / beat, 2), round((start + best_phase / _STEPS) % beat, 3), round(confidence, 2))


def find_beat(ffmpeg: str, source: str) -> Beat | None:
    """The song's beat, or None when it has no clear one. Never raises."""
    # The app asks for the stream and the orbit at the same time: the second
    # request waits for the first one's answer instead of working it out again.
    with _lock:
        if source in _cache:
            return _cache[source]
        working = _busy.setdefault(source, Lock())
    with working:
        with _lock:
            if source in _cache:
                return _cache[source]
        try:
            start = _FROM
            pcm = _decode(ffmpeg, source, start)
            if len(pcm) < 15 * _RATE:  # short song
                start = 0
                pcm = _decode(ffmpeg, source, start)
            if not pcm:
                raise RuntimeError("no audio")
            beat = analyse(pcm, start)
        except Exception as e:
            log.warning("Beat detection failed: %s", e)
            return None  # not cached: a network error may pass
        finally:
            with _lock:
                _busy.pop(source, None)
        with _lock:
            _cache[source] = beat
            while len(_cache) > 500:
                _cache.popitem(last=False)
        return beat
