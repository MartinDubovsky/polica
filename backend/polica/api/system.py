"""Health, version, changelog and first-run setup."""

from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import text

from polica.api.auth import SessionOut, start_session
from polica.api.deps import DB, State, client_ip
from polica.services import auth as auth_service
from polica.services.errors import Conflict, Forbidden, NotFound
from polica.version import get_version

router = APIRouter(tags=["system"])

CHANGELOG_DIR_CANDIDATES = (
    Path(__file__).resolve().parents[3] / "changelog",  # repository checkout
    Path("/app/changelog"),  # container image
)


class HealthOut(BaseModel):
    status: Literal["ok"]
    version: str


class VersionOut(BaseModel):
    version: str


class ChangelogOut(BaseModel):
    lang: str
    markdown: str


class SetupStatus(BaseModel):
    needs_setup: bool


class SetupIn(BaseModel):
    email: str
    display_name: str
    password: str
    locale: Literal["sk", "en", "de", "es"] = "sk"
    setup_code: Annotated[str, Field(max_length=100)]  # printed to the server log


@router.get("/health", response_model=HealthOut)
def health(db: DB) -> HealthOut:
    db.execute(text("SELECT 1"))
    return HealthOut(status="ok", version=get_version())


@router.get("/version", response_model=VersionOut)
def version() -> VersionOut:
    return VersionOut(version=get_version())


@router.get("/changelog", response_model=ChangelogOut)
def changelog(lang: Literal["sk", "en", "de", "es"] = "sk") -> ChangelogOut:
    for directory in CHANGELOG_DIR_CANDIDATES:
        path = directory / f"{lang}.md"
        if path.is_file():
            return ChangelogOut(lang=lang, markdown=path.read_text(encoding="utf-8"))
    raise NotFound("changelog not found")


@router.get("/setup", response_model=SetupStatus)
def setup_status(db: DB) -> SetupStatus:
    return SetupStatus(needs_setup=auth_service.needs_setup(db))


@router.post("/setup", response_model=SessionOut, status_code=201)
def setup(body: SetupIn, request: Request, response: Response, db: DB, state: State) -> SessionOut:
    """Create the first account (the instance administrator)."""
    if not auth_service.needs_setup(db):
        raise Conflict("already set up", code="already_set_up")
    db.rollback()  # look again inside the lock, with a fresh view of the database
    ip = client_ip(request, state)
    state.login_guard.check_ip(ip)
    try:
        with state.first_run.claim(body.setup_code):
            user = auth_service.setup_first_user(
                db,
                email=body.email,
                display_name=body.display_name,
                password=body.password,
                locale=body.locale,
            )
            session = start_session(request, response, db, state, user)
            db.commit()
            return session
    except Forbidden:
        state.login_guard.failed("", ip)
        raise
