from datetime import datetime, timezone

from fastapi import APIRouter

from ..core.config import get_settings

router = APIRouter(tags=["Health"])


@router.get("/api/health")
async def health():
    return {"status": "ok"}


@router.get("/api/app/header-peek", tags=["App settings"])
async def header_peek():
    """When the app plays the Home header "door peek" GIF. Change with
    HEADER_PEEK_ENABLED / HEADER_PEEK_INTERVAL_MINUTES in .env."""
    s = get_settings()
    minutes = max(1.0, float(s.HEADER_PEEK_INTERVAL_MINUTES))
    return {
        "enabled": s.HEADER_PEEK_ENABLED,
        "interval_seconds": int(minutes * 60),
        "server_time": datetime.now(timezone.utc).isoformat(),
    }
