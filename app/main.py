"""SoundWave Tamil API.

Run:  uvicorn app.main:app --reload
Docs: http://localhost:8000/docs

Layout:
  core/          settings, database engine, password + JWT helpers
  models/        database tables (one module per area)
  schemas/       request / response bodies
  repositories/  database queries
  services/      business rules, JioSaavn client, file storage, startup seed
  dependencies/  FastAPI dependencies: DB session, login, permissions
  routers/       endpoints, one module per area
  routes/        registers every router on the app
  middleware/    CORS, request id + timing
  exceptions/    API error types and handlers
  utils/         small helpers (ids, time)
"""

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from .core.config import get_settings
from .core.database import create_tables
from .exceptions.handlers import register_exception_handlers
from .middleware import register_middleware
from .routes import api_router
from .services.seed import seed

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("soundwave")
settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.SECRET_KEY.startswith("change-this"):
        log.warning("SECRET_KEY is the default value — set a long random SECRET_KEY in .env before going live.")
    await create_tables()
    await seed()
    if not settings.supabase_enabled:
        log.info("Supabase not configured: uploads are saved in ./%s and served at /media", settings.MEDIA_DIR)
    yield


app = FastAPI(title="SoundWave Tamil API", version="1.1.0", lifespan=lifespan)

register_middleware(app, settings)
register_exception_handlers(app)
app.include_router(api_router)

Path(settings.MEDIA_DIR).mkdir(parents=True, exist_ok=True)
app.mount("/media", StaticFiles(directory=settings.MEDIA_DIR), name="media")
