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


@router.get("/api/app/version", tags=["App settings"])
async def app_version():
    """Latest Android APK, for the app's "New update available" popup.
    Set the APP_* values in .env / Render environment after each release."""
    s = get_settings()
    # Phones download the same APK type they installed: Android won't install
    # a universal APK over a per-CPU one (it sees it as an older version).
    apk_urls = {abi: s.APP_APK_URL_TEMPLATE.replace("{abi}", abi) for abi in ("universal", "arm64", "armv7", "x86_64")}
    return {
        "latest_version": s.APP_LATEST_VERSION,
        "build_number": s.APP_BUILD_NUMBER,
        "force_update": s.APP_FORCE_UPDATE,
        "min_build_number": s.APP_MIN_BUILD_NUMBER,
        "apk_url": apk_urls["universal"],
        "apk_urls": apk_urls,
        "release_notes": s.APP_RELEASE_NOTES,
    }


# Same response without the /api prefix (the path in the release checklist).
router.add_api_route("/app/version", app_version, methods=["GET"], include_in_schema=False)
