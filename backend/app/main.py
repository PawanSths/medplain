from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException

from .api import info, reports, system
from .core import crypto
from .core.config import get_settings
from .core.db import migrate, session_factory
from .core.errors import AppError
from .core.logs import log, log_exception, setup
from .services.documents import store

CSP = "default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    setup(get_settings().log_level)
    crypto.key_state()  # a malformed key must stop the start, not surface later
    migrate()
    with session_factory()() as db:
        store.startup_cleanup(db)

    async def hourly() -> None:
        while True:
            await asyncio.sleep(3600)

            def purge() -> None:
                with session_factory()() as db:
                    store.purge_expired(db)

            try:
                await asyncio.to_thread(purge)
            except Exception as e:
                log_exception("purge_error", e)

    task = asyncio.create_task(hourly())
    log.info("started version=%s", system.VERSION)
    yield
    task.cancel()
    with suppress(asyncio.CancelledError):
        await task


app = FastAPI(title="MedPlain", version=system.VERSION, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(system.router)
app.include_router(info.router)
app.include_router(reports.router)


def _error(code: str, message: str, status: int) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status)


@app.exception_handler(AppError)
async def app_error(_: Request, e: AppError) -> JSONResponse:
    return _error(e.code, e.message, e.status)


@app.exception_handler(RequestValidationError)
async def invalid(_: Request, e: RequestValidationError) -> JSONResponse:
    # The default handler echoes the submitted values, which may be health information.
    fields = ", ".join(sorted({str(x["loc"][-1]) for x in e.errors()}))[:200]
    return _error("invalid_input", f"Some information is missing or not allowed: {fields}.", 422)


@app.exception_handler(HTTPException)
async def http_error(_: Request, e: HTTPException) -> JSONResponse:
    return _error("not_found" if e.status_code == 404 else "http_error", "That page or action does not exist." if e.status_code == 404 else "That request is not allowed.", e.status_code)


@app.middleware("http")
async def guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    s = get_settings()
    rid, began = uuid.uuid4().hex[:12], time.perf_counter()
    host = request.headers.get("host", "").rsplit(":", 1)[0].strip("[]").lower()
    origin = request.headers.get("origin")
    if host not in {h.strip() for h in s.allowed_hosts.split(",")}:  # DNS rebinding
        response: Response = _error("bad_host", "This address is not allowed.", 400)
    elif request.url.path.startswith("/api/") and request.headers.get("sec-fetch-site") in ("cross-site", "same-site") and not (origin and origin in s.dev_origins.split(",")):
        # Another website, even with a plain GET, must not start lookups or fill the history.
        response = _error("bad_origin", "This request came from another website and was blocked.", 403)
    elif origin and origin not in {f"{request.url.scheme}://{request.headers['host']}", *s.dev_origins.split(",")}:
        response = _error("bad_origin", "This request came from another website and was blocked.", 403)
    elif request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("x-medplain") != "1":  # cross-site forms cannot set this
        response = _error("bad_origin", "This request was blocked.", 403)
    else:
        try:
            response = await call_next(request)
        except Exception as e:
            log_exception("request_error", e, rid=rid)
            response = _error("internal", "Something went wrong. Please try again.", 500)
    route = getattr(request.scope.get("route"), "path", "-")  # the template, so no ids or search words
    log.info("request rid=%s method=%s route=%s status=%d ms=%d", rid, request.method, route, response.status_code, (time.perf_counter() - began) * 1000)
    response.headers.update({"X-Request-Id": rid, "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY", "Content-Security-Policy": CSP, "Cross-Origin-Resource-Policy": "same-origin"})
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


def _assets(root: Path) -> dict[str, Path]:
    return {f.relative_to(root).as_posix(): f for f in root.rglob("*") if f.is_file()}


@app.get("/{path:path}", include_in_schema=False)
def frontend(path: str) -> Response:
    if path.startswith("api/"):
        raise HTTPException(404)
    root = get_settings().frontend_dist
    # Look the name up in a list. Building a path from the request would let a crafted
    # network address make Windows connect to another computer.
    if found := _assets(root).get(path):
        return FileResponse(found)
    index = root / "index.html"
    if not index.exists():
        return _error("no_frontend", "The user interface has not been built yet. Run scripts/setup.ps1.", 503)
    return FileResponse(index, headers={"Cache-Control": "no-cache"})
