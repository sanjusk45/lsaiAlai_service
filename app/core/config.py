from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configuration comes from environment variables / the .env file."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Database (PostgreSQL in production; any SQLAlchemy async URL works).
    DATABASE_URL: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/soundwave"

    # JWT
    SECRET_KEY: str = "change-this-to-a-secure-random-jwt-secret"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 30

    # Login lockout: this many wrong passwords within the window locks that login.
    LOGIN_MAX_FAILED: int = 5
    LOGIN_LOCK_MINUTES: int = 15

    # Supabase Storage (optional: without it, uploads are stored in MEDIA_DIR)
    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_KEY: str = ""
    SUPABASE_BUCKET: str = "tamil-audio"

    # Local file storage fallback
    MEDIA_DIR: str = "media"
    PUBLIC_BASE_URL: str = "http://localhost:8000"


    # Default Super Admin created on startup if missing
    ADMIN_EMAIL: str = "admin@spotify.local"
    ADMIN_PASSWORD: str = "123456"
    ADMIN_NAME: str = "Super Admin"

    # Comma-separated list, or "*"
    CORS_ORIGINS: str = "*"

    # Storage quota shown on the admin dashboard (MB)
    STORAGE_QUOTA_MB: float = 10240

    # Home header "door peek" GIF: on/off and how often the app plays it.
    HEADER_PEEK_ENABLED: bool = True
    HEADER_PEEK_INTERVAL_MINUTES: float = 10

    # In-app update for the Android APK (served at /api/app/version).
    # Raise APP_BUILD_NUMBER to the new "+N" from pubspec.yaml after uploading
    # the new APK to GitHub Releases; phones with a lower build get the popup.
    APP_LATEST_VERSION: str = "1.0.1"
    APP_BUILD_NUMBER: int = 2
    # True = users must update (popup has no "Later"). Builds below
    # APP_MIN_BUILD_NUMBER are also forced to update.
    APP_FORCE_UPDATE: bool = False
    APP_MIN_BUILD_NUMBER: int = 1
    # Download link for each APK type; "{abi}" becomes universal / arm64 /
    # armv7 / x86_64 (upload all four to every GitHub release with these
    # names). "latest/download" always points at the newest release, so this
    # link does not change between versions.
    APP_APK_URL_TEMPLATE: str = "https://github.com/sanjusk45/IsaiAlai_flutter/releases/latest/download/IsaiAlai-{abi}.apk"
    APP_RELEASE_NOTES: str = "புதிய தமிழ் பாடல்கள் மற்றும் 8D ஆடியோ மேம்பாடுகள்!"

    @property
    def supabase_enabled(self) -> bool:
        return bool(self.SUPABASE_URL and self.SUPABASE_SERVICE_KEY)

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
