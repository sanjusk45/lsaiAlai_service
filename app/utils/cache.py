"""Tiny in-memory TTL cache for slow, shared JioSaavn calls (home modules,
charts...). Per process; fine for one server, use Redis when scaling out."""

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

_store: dict[str, tuple[float, Any]] = {}
_locks: dict[str, asyncio.Lock] = {}


async def cached(key: str, ttl_seconds: float, produce: Callable[[], Awaitable[Any]]) -> Any:
    """Return the cached value for ``key`` or compute it once (concurrent
    callers wait for the same computation). Empty results are not cached."""
    hit = _store.get(key)
    if hit and hit[0] > time.monotonic():
        return hit[1]
    lock = _locks.setdefault(key, asyncio.Lock())
    async with lock:
        hit = _store.get(key)
        if hit and hit[0] > time.monotonic():
            return hit[1]
        value = await produce()
        if value:
            _store[key] = (time.monotonic() + ttl_seconds, value)
        return value


def clear() -> None:
    _store.clear()
