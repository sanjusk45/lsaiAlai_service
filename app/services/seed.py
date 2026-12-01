"""Startup data: default Super Admin, plus the genres and moods the app's
Browse screen expects (only inserted when the tables are empty)."""

import logging

from sqlalchemy import func, select

from ..core.config import get_settings
from ..core.database import SessionLocal
from ..core.security import hash_password
from ..models import ArtistCategory, Genre, MoodGenre, User, UserSettings
from ..repositories import super_admin_repository
from .movies import DEFAULT_CATEGORIES
from .super_admins import link_unlinked_users, make_super_admin

log = logging.getLogger(__name__)
settings = get_settings()

GENRES = [
    ("Tamil Kuthu", 0xFFE8115B),
    ("Anirudh Hits", 0xFF1E3264),
    ("AR Rahman Classics", 0xFF8D67AB),
    ("Yuvan Vibes", 0xFFE1118C),
    ("Sid Sriram Melodies", 0xFF148A08),
]

MOODS = [
    ("Chill", 0xFF477D95, ["Sid Sriram Melodies", "AR Rahman Classics"]),
    ("Workout", 0xFFBA5D07, ["Tamil Kuthu", "Anirudh Hits"]),
    ("Lo-Fi", 0xFF503750, ["Yuvan Vibes", "Sid Sriram Melodies"]),
    ("Romance", 0xFFDC148C, ["Yuvan Vibes", "Sid Sriram Melodies"]),
    ("Party", 0xFFAF2896, ["Tamil Kuthu", "Anirudh Hits"]),
]


async def seed() -> None:
    async with SessionLocal() as db:
        email = settings.ADMIN_EMAIL.lower()
        admin = (await db.execute(select(User).where(func.lower(User.email) == email))).scalar_one_or_none()
        if admin is None:
            admin = User(
                name=settings.ADMIN_NAME,
                email=email,
                password_hash=hash_password(settings.ADMIN_PASSWORD),
                role="admin",
                bio="Tamil Music Enthusiast • Super Admin",
            )
            admin.settings = UserSettings()
            db.add(admin)
            log.warning("Created default Super Admin %s — change its password.", email)
        await db.flush()

        # The default admin is the main (primary) Super Admin.
        sa = await make_super_admin(db, admin)
        if await super_admin_repository.get_primary(db) is None:
            sa.is_primary = True
            await db.flush()

        # Older databases: every admin needs a super_admins row.
        for u in (await db.execute(select(User).where(User.role == "admin"))).scalars():
            await make_super_admin(db, u)

        linked = await link_unlinked_users(db)
        if linked:
            log.info("Linked %d user(s) to the main Super Admin", linked)

        if not await db.scalar(select(func.count()).select_from(ArtistCategory)):
            for i, (name, slug) in enumerate(DEFAULT_CATEGORIES):
                db.add(ArtistCategory(name=name, slug=slug, sort_order=i))

        genre_count = await db.scalar(select(func.count()).select_from(Genre))
        if not genre_count:
            by_name: dict[str, Genre] = {}
            for i, (name, color) in enumerate(GENRES):
                g = Genre(name=name, color_value=color, sort_order=i)
                db.add(g)
                by_name[name] = g
            for i, (name, color, includes) in enumerate(MOODS):
                m = Genre(name=name, color_value=color, is_mood=True, sort_order=100 + i)
                db.add(m)
                await db.flush()
                for gname in includes:
                    db.add(MoodGenre(mood_id=m.id, genre_id=by_name[gname].id))
        await db.commit()
