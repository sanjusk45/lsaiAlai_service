"""File storage: Supabase Storage when configured, otherwise a local folder
served by the API at /media (handy for development)."""

import asyncio
import logging
import mimetypes
import uuid
from dataclasses import dataclass
from pathlib import Path

from fastapi import UploadFile

from ..core.config import get_settings
from ..exceptions import BadRequestError, PayloadTooLargeError, UnsupportedMediaError

log = logging.getLogger(__name__)
settings = get_settings()

AUDIO_TYPES = {"audio/mpeg", "audio/mp3", "audio/mp4", "audio/x-m4a", "audio/aac", "audio/wav", "audio/x-wav", "audio/ogg", "audio/flac"}
IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_AUDIO_MB = 50
MAX_IMAGE_MB = 8


@dataclass
class StoredFile:
    url: str
    path: str  # key inside the bucket / media folder, used to delete later
    size_mb: float
    content_type: str


def _content_type(upload: UploadFile) -> str:
    ct = (upload.content_type or "").lower()
    if not ct or ct == "application/octet-stream":
        ct = mimetypes.guess_type(upload.filename or "")[0] or ""
    return ct


async def save_upload(upload: UploadFile, folder: str, kind: str) -> StoredFile:
    """Validate and store an uploaded audio or image file."""
    ct = _content_type(upload)
    allowed, max_mb = (AUDIO_TYPES, MAX_AUDIO_MB) if kind == "audio" else (IMAGE_TYPES, MAX_IMAGE_MB)
    if ct not in allowed:
        raise UnsupportedMediaError(f"Unsupported {kind} type: {ct or 'unknown'}")
    data = await upload.read()
    size_mb = len(data) / (1024 * 1024)
    if not data:
        raise BadRequestError(f"The {kind} file is empty")
    if size_mb > max_mb:
        raise PayloadTooLargeError(f"The {kind} file is larger than {max_mb} MB")

    ext = Path(upload.filename or "").suffix.lower() or (mimetypes.guess_extension(ct) or "")
    key = f"{folder}/{uuid.uuid4().hex}{ext}"

    if settings.supabase_enabled:
        url = await asyncio.to_thread(_supabase_upload, key, data, ct)
    else:
        target = Path(settings.MEDIA_DIR) / key
        target.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(target.write_bytes, data)
        url = f"{settings.PUBLIC_BASE_URL.rstrip('/')}/media/{key}"
    return StoredFile(url=url, path=key, size_mb=round(size_mb, 4), content_type=ct)


async def delete_file(path: str) -> None:
    if not path:
        return
    try:
        if settings.supabase_enabled:
            await asyncio.to_thread(_supabase_client().storage.from_(settings.SUPABASE_BUCKET).remove, [path])
        else:
            target = Path(settings.MEDIA_DIR) / path
            if target.is_file():
                await asyncio.to_thread(target.unlink)
    except Exception as e:  # storage cleanup must never break the request
        log.warning("Could not delete stored file %s: %s", path, e)


_client = None


def _supabase_client():
    global _client
    if _client is None:
        from supabase import create_client

        _client = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_KEY)
    return _client


def _supabase_upload(key: str, data: bytes, content_type: str) -> str:
    bucket = _supabase_client().storage.from_(settings.SUPABASE_BUCKET)
    bucket.upload(key, data, {"content-type": content_type, "upsert": "false"})
    return bucket.get_public_url(key)
