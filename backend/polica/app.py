"""Application factory."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import APIRouter, FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from polica import migrate
from polica.api import auth, catalog, entities, errors, libraries, middleware, system
from polica.api.deps import AppState
from polica.api.errors import error_body
from polica.config import Settings, get_settings
from polica.db import Database
from polica.logging_setup import setup_logging
from polica.metadata.service import MetadataService
from polica.services.auth import LoginGuard
from polica.version import get_version

log = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None, *, metadata: MetadataService | None = None
) -> FastAPI:
    settings = settings or get_settings()
    settings.ensure_dirs()
    setup_logging(settings)
    migrate.upgrade(settings)

    state = AppState(
        settings=settings,
        database=Database(settings.database_url),
        login_guard=LoginGuard(settings),
        metadata=metadata or MetadataService(settings),
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        log.info("polica started", extra={"version": get_version()})
        yield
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
    api.include_router(libraries.router)
    api.include_router(catalog.router)
    for router in entities.all_routers():
        api.include_router(router)

    @api.api_route(
        "/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False
    )
    def api_not_found(path: str) -> JSONResponse:
        return JSONResponse(error_body("not_found", "no such endpoint"), status_code=404)

    app.include_router(api)
    errors.install(app)
    middleware.install(app, settings)
    if settings.static_dir:
        _mount_frontend(app, settings.static_dir)
    return app


def _mount_frontend(app: FastAPI, static_dir: Path) -> None:
    """Serve the built SPA; unknown paths fall back to index.html (client routing)."""
    index = static_dir / "index.html"
    app.mount("/_app", StaticFiles(directory=static_dir / "_app", check_dir=False), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        candidate = (static_dir / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(static_dir.resolve()):
            return FileResponse(candidate)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
