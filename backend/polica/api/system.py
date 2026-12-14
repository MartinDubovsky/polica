"""Health, version, changelog and first-run setup."""

from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel
from sqlalchemy import text

from polica.api.auth import SessionOut, start_session
from polica.api.deps import DB, State
from polica.services import auth as auth_service
from polica.services.errors import NotFound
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
    user = auth_service.setup_first_user(
        db,
        email=body.email,
        display_name=body.display_name,
        password=body.password,
        locale=body.locale,
    )
    return start_session(request, response, db, state, user)
