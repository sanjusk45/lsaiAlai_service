"""Database engine, session factory and table creation."""

from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from .config import get_settings

settings = get_settings()

engine = create_async_engine(settings.DATABASE_URL, pool_pre_ping=True)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


class Base(DeclarativeBase):
    pass


async def create_tables() -> None:
    """Creates every table that does not exist yet (safe to run on each start)."""
    from .. import models  # noqa: F401  (registers the tables)

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_add_missing_columns)


def _add_missing_columns(sync_conn) -> None:
    """create_all() does not add new columns to tables that already exist.
    Add the few columns introduced after the first release."""
    columns = {c["name"] for c in inspect(sync_conn).get_columns("users")}
    if "super_admin_id" not in columns:
        sync_conn.execute(
            text("ALTER TABLE users ADD COLUMN super_admin_id VARCHAR(40) REFERENCES super_admins(id) ON DELETE SET NULL")
        )
        sync_conn.execute(text("CREATE INDEX IF NOT EXISTS ix_users_super_admin_id ON users (super_admin_id)"))

    # genres.color_value was INTEGER at first; ARGB colours need BIGINT (PostgreSQL only).
    if sync_conn.dialect.name == "postgresql":
        cols = {c["name"]: c for c in inspect(sync_conn).get_columns("genres")}
        if "color_value" in cols and "BIGINT" not in str(cols["color_value"]["type"]).upper():
            sync_conn.execute(text("ALTER TABLE genres ALTER COLUMN color_value TYPE BIGINT"))

    # Indexes added to tables that already existed are not created by create_all().
    for table in Base.metadata.sorted_tables:
        for index in table.indexes:
            index.create(sync_conn, checkfirst=True)
