"""FastAPI dependencies: database session and access control."""

from .auth import (
    catalog_admin,
    get_current_user,
    get_optional_user,
    get_super_admin,
    require_admin,
    require_moderator,
    require_permission,
    require_primary_admin,
    users_admin,
)
from .database import get_db

__all__ = [
    "catalog_admin",
    "get_current_user",
    "get_db",
    "get_optional_user",
    "get_super_admin",
    "require_admin",
    "require_moderator",
    "require_permission",
    "require_primary_admin",
    "users_admin",
]
