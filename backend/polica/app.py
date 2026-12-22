"""Application factory."""

import asyncio
import base64
import contextlib
import functools
import hashlib
import logging
import re
from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager, AsyncExitStack, asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import APIRouter, FastAPI
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from polica import backups, jobs, mailer, mcp, migrate, search
from polica.api import (
    admin,
    auth,
    browse,
    catalog,
    entities,
    errors,
    export,
    files,
    libraries,
    middleware,
    notes,
    notifications,
    oauth,
    photos,
    proposals,
    reader,
    reading,
    stats,
    system,
    transfer,
)
from polica.api.body_limit import BodyLimit
from polica.api.deps import SESSION_COOKIE, AppState
from polica.api.errors import error_body
from polica.config import Settings, get_settings
from polica.db import Database
from polica.filejobs import FileWorker
from polica.logging_setup import setup_logging
from polica.metadata.service import MetadataService
from polica.secret_box import SecretBox
from polica.services import auth as auth_service
from polica.services import integrations
from polica.services.auth import FirstRun, LoginGuard
from polica.version import get_version

log = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None, *, metadata: MetadataService | None = None
) -> FastAPI:
    settings = settings or get_settings()
    settings.ensure_dirs()
    setup_logging(settings)
    migrate.upgrade(settings)

    # A metadata service given by the caller (tests) keeps its HTTP client.
    shared_http = metadata.http if metadata is not None else None

    def make_metadata(effective: Settings) -> MetadataService:
        return MetadataService(effective, http=shared_http)

    box = SecretBox(settings.data_dir)
    database = Database(settings.database_url)
    with database.session_factory() as db:
        if search.ensure_index(db):
            db.commit()
            log.info("search index rebuilt")
        effective = integrations.effective(settings, db, box)
    state = AppState(
        settings=settings,
        database=database,
        login_guard=LoginGuard(settings),
        metadata=make_metadata(effective),
        box=box,
        make_metadata=make_metadata,
        first_run=FirstRun(settings.setup_code),
    )

    state.files = FileWorker(settings, database, lambda: state.metadata)

    mcp_sessions: list[AbstractAsyncContextManager[None]] = []

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        log.info("polica started", extra={"version": get_version()})
        _announce_first_run(state)
        async with AsyncExitStack() as stack:
            for running in mcp_sessions:
                await stack.enter_async_context(running)
            tasks: list[asyncio.Task[None]] = []
            assert state.files is not None
            tasks.append(asyncio.create_task(state.files.loop(), name="files"))
            if settings.backup_enabled:
                on_failure = functools.partial(jobs.backup_failed, settings, state.database)
                tasks.append(
                    asyncio.create_task(
                        backups.scheduler(settings, lambda _: on_failure()), name="backups"
                    )
                )
            if mailer.configured(settings):
                tasks.append(
                    asyncio.create_task(
                        jobs.digest_loop(settings, state.database), name="notifications"
                    )
                )
            yield
            for task in tasks:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
        state.database.dispose()
        state.metadata.http.close()

    docs = settings.expose_api_docs
    app = FastAPI(
        title="Polica API",
        version=get_version(),
        lifespan=lifespan,
        openapi_url="/api/v1/openapi.json",
        docs_url="/api/docs" if docs else None,
        redoc_url=None,
    )
    app.state.polica = state

    api = APIRouter(prefix="/api/v1")
    api.include_router(system.router)
    api.include_router(auth.router)
    api.include_router(auth.invites)
    api.include_router(transfer.imports)  # before /libraries/{library_id}
    api.include_router(libraries.router)
    api.include_router(catalog.router)
    api.include_router(browse.router)
    api.include_router(reading.router)
    api.include_router(photos.router)  # before the generic /shelf-photos routes
    api.include_router(notes.router)  # before the generic /notes routes
    api.include_router(reader.router)
    api.include_router(files.router)  # before the generic /files routes
    api.include_router(proposals.router)
    api.include_router(stats.router)
    api.include_router(export.router)
    api.include_router(transfer.exports)
    api.include_router(transfer.csv_imports)
    api.include_router(oauth.router)
    api.include_router(admin.router)
    api.include_router(notifications.router)
    for router in entities.all_routers():
        api.include_router(router)

    @api.api_route(
        "/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False
    )
    def api_not_found(path: str) -> JSONResponse:
        return JSONResponse(error_body("not_found", "no such endpoint"), status_code=404)

    app.include_router(api)
    app.include_router(reading.feeds)
    running = mcp.install(app, state)
    if running is not None:
        mcp_sessions.append(running)
    errors.install(app)
    middleware.install(app, settings)

    def signed_in(token: str) -> bool:
        with database.session_factory() as db:
            return auth_service.resolve_session(db, settings, token) is not None

    # added last, so it runs first
    app.add_middleware(BodyLimit, settings=settings, cookie=SESSION_COOKIE, signed_in=signed_in)
    if settings.static_dir:
        _mount_frontend(app, settings.static_dir)
    return app


def _announce_first_run(state: AppState) -> None:
    """While there is no account, tell whoever reads the log how to create the first.
    The code is worthless once the account exists, so it may be logged."""
    with state.database.session_factory() as db:
        if auth_service.needs_setup(db):
            url = f"{state.settings.public_url}/setup#{state.first_run.code}"
            log.warning(
                "no account yet: create the administrator at %s (setup code %s)",
                url,
                state.first_run.code,
            )


class _Assets(StaticFiles):
    """Built assets; files under ``immutable/`` have hashed names and never change.

    The rest (``version.json``, which the SPA reads to notice a new deployment) is
    revalidated on every request.
    """

    def file_response(self, full_path: Any, *args: Any, **kwargs: Any) -> Response:
        response = super().file_response(full_path, *args, **kwargs)
        if "/immutable/" in str(full_path).replace("\\", "/"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        else:
            response.headers["Cache-Control"] = "no-cache"
        return response


_INLINE_SCRIPT = re.compile(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", re.DOTALL | re.I)


def spa_csp(html: str) -> str:
    """CSP for the SPA page: allow exactly its inline bootstrap scripts, by hash."""
    hashes = [
        "'sha256-" + base64.b64encode(hashlib.sha256(m.encode()).digest()).decode() + "'"
        for m in _INLINE_SCRIPT.findall(html)
    ]
    return middleware.CSP.replace("script-src 'self'", " ".join(["script-src 'self'", *hashes]))


def _mount_frontend(app: FastAPI, static_dir: Path) -> None:
    """Serve the built SPA; unknown paths fall back to index.html (client routing)."""
    index_html = (static_dir / "index.html").read_text(encoding="utf-8")
    index_headers = {"Cache-Control": "no-cache", "Content-Security-Policy": spa_csp(index_html)}
    root = static_dir.resolve()
    app.mount("/_app", _Assets(directory=static_dir / "_app", check_dir=False), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> Response:
        candidate = (static_dir / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(root):
            return FileResponse(candidate)
        return HTMLResponse(index_html, headers=index_headers)
