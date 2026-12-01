"""Exception handlers registered on the app."""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from ..services.saavn_engine import SaavnError

log = logging.getLogger("soundwave.errors")


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(SaavnError)
    async def saavn_error(request: Request, exc: SaavnError):
        log.warning("JioSaavn error on %s: %s", request.url.path, exc)
        return JSONResponse(status_code=502, content={"detail": f"Music service unavailable: {exc}"})

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception):
        # Log the details; never send stack traces or internals to the client.
        request_id = getattr(request.state, "request_id", "-")
        log.exception("Unhandled error [%s] %s %s", request_id, request.method, request.url.path)
        return JSONResponse(status_code=500, content={"detail": "Something went wrong", "request_id": request_id})
