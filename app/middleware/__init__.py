"""HTTP middleware: CORS and per-request id / timing."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from ..core.config import Settings
from .request_context import RequestContextMiddleware


def register_middleware(app: FastAPI, settings: Settings) -> None:
    origins = settings.cors_origins
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        # Browsers refuse credentials with a wildcard origin; tokens go in headers anyway.
        allow_credentials="*" not in origins,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID"],
    )


__all__ = ["RequestContextMiddleware", "register_middleware"]
