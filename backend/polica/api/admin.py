"""Instance administration: backups, email, integrations. Only the instance administrator."""

import os
import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from polica import backups, filejobs, mailer
from polica.api.deps import CtxDep, RequiredAuth, State
from polica.db import utcnow
from polica.secret_box import SecretBox
from polica.services import integrations, libraries, mail_texts
from polica.services.errors import Conflict, Forbidden, NotFound

router = APIRouter(prefix="/admin", tags=["admin"])


def require_admin(auth: RequiredAuth) -> None:
    if not auth.user.is_instance_admin:
        raise Forbidden("only the instance administrator can do this")


Admin = Annotated[None, Depends(require_admin)]


class VerificationOut(BaseModel):
    ok: bool
    checked_at: datetime
    message: str


class BackupOut(BaseModel):
    name: str
    kind: Literal["auto", "manual", "pre-migration"]
    created_at: datetime
    size: int
    verification: VerificationOut | None


class BackupSettingsOut(BaseModel):
    enabled: bool
    time: str
    timezone: str
    keep_daily: int
    keep_weekly: int
    keep_monthly: int
    include_library: bool
    directory: str


class BackupsOut(BaseModel):
    settings: BackupSettingsOut
    available: bool
    """False when the backup directory cannot be read (disk or NAS not mounted)."""
    next_run: datetime | None
    last_success: datetime | None
    last_error: str | None
    last_attempt: datetime | None
    items: list[BackupOut]


def _when(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _out(state: State, b: backups.Backup) -> BackupOut:
    v = backups.verification(state.settings, b.name)
    return BackupOut(
        name=b.name,
        kind=b.kind,
        created_at=b.created_at,
        size=b.size,
        verification=VerificationOut(ok=v.ok, checked_at=v.checked_at, message=v.message)
        if v
        else None,
    )


@router.get("/backups", response_model=BackupsOut)
def list_backups(_: Admin, state: State) -> BackupsOut:
    s = state.settings
    try:
        items = [_out(state, b) for b in backups.list_backups(s)]
        available = True
    except backups.BackupError:
        items, available = [], False
    status = backups.read_status(s)
    last_error = status.get("last_error")
    return BackupsOut(
        settings=BackupSettingsOut(
            enabled=s.backup_enabled,
            time=s.backup_time,
            timezone=s.timezone,
            keep_daily=s.backup_keep_daily,
            keep_weekly=s.backup_keep_weekly,
            keep_monthly=s.backup_keep_monthly,
            include_library=s.backup_include_library,
            directory=str(s.backup_dir),
        ),
        available=available,
        next_run=backups.next_run(s, utcnow()) if s.backup_enabled else None,
        last_success=_when(status.get("last_success")),
        last_error=last_error if isinstance(last_error, str) else None,
        last_attempt=_when(status.get("last_attempt")),
        items=items,
    )


@router.post("/backups", response_model=BackupOut, status_code=201)
async def create_backup(_: Admin, state: State) -> BackupOut:
    try:
        backup = await run_in_threadpool(backups.create, state.settings, "manual")
    except backups.BackupBusy as e:
        raise Conflict("a backup is already running", code="backup_busy") from e
    except backups.BackupError as e:
        raise Conflict(str(e), code="backup_failed") from e
    await run_in_threadpool(backups.verify, state.settings, backup.name)
    return _out(state, backup)


@router.post("/backups/{name}/verify", response_model=BackupOut)
async def verify_backup(name: str, _: Admin, state: State) -> BackupOut:
    try:
        await run_in_threadpool(backups.verify, state.settings, name)
        return _out(state, backups.find(state.settings, name))
    except (FileNotFoundError, backups.BackupError) as e:
        raise NotFound("backup not found") from e


@router.get(
    "/backups/{name}",
    response_class=FileResponse,
    responses={200: {"content": {"application/zip": {}, "application/octet-stream": {}}}},
)
def download_backup(name: str, _: Admin, state: State) -> FileResponse:
    try:
        backup = backups.find(state.settings, name)
    except (FileNotFoundError, backups.BackupError) as e:
        raise NotFound("backup not found") from e
    media = "application/zip" if name.endswith(".zip") else "application/octet-stream"
    return FileResponse(backup.path, media_type=media, filename=backup.name)


@router.delete("/backups/{name}", status_code=204)
def delete_backup(name: str, _: Admin, state: State) -> Response:
    try:
        backups.delete(state.settings, name)
    except (FileNotFoundError, backups.BackupError) as e:
        raise NotFound("backup not found") from e
    return Response(status_code=204)


class MailOut(BaseModel):
    configured: bool
    host: str | None
    port: int
    starttls: bool
    sender: str | None
    username: str | None
    password_set: bool
    notify_time: str
    timezone: str


@router.get("/mail", response_model=MailOut)
def mail_settings(_: Admin, state: State) -> MailOut:
    s = state.settings
    return MailOut(
        configured=mailer.configured(s),
        host=s.smtp_host,
        port=s.smtp_port,
        starttls=s.smtp_starttls and s.smtp_port != 465,
        sender=s.smtp_from,
        username=s.smtp_username,
        password_set=bool(s.smtp_password),
        notify_time=s.notify_time,
        timezone=s.timezone,
    )


class MailTestOut(BaseModel):
    to: str


@router.post("/mail/test", response_model=MailTestOut)
async def mail_test(_: Admin, auth: RequiredAuth, state: State) -> MailTestOut:
    """Send a test message to the administrator's own address."""
    subject, text = mail_texts.test(auth.user.locale, state.settings.public_url)
    try:
        await run_in_threadpool(mailer.send, state.settings, auth.user.email, subject, text)
    except mailer.MailError as e:
        raise Conflict(str(e), code="mail_failed") from e
    return MailTestOut(to=auth.user.email)


# ---------------------------------------------------------------- integrations


class IntegrationSettingOut(BaseModel):
    key: str
    kind: Literal["bool", "text", "secret"]
    provider: Literal["google_books", "open_library", "obalky_knih"]
    value: bool | str | None
    source: Literal["env", "ui", "default"]
    """env: given on the server, cannot be changed here."""
    is_set: bool
    hint: str | None
    unreadable: bool


class IntegrationsOut(BaseModel):
    settings: list[IntegrationSettingOut]


class IntegrationsIn(BaseModel):
    """Settings to change; null (or an empty text) clears a setting."""

    changes: dict[str, bool | str | None] = Field(max_length=20)


class IntegrationCheckOut(BaseModel):
    ok: bool
    found: bool
    error: str | None


def _integrations(values: list[integrations.Value]) -> IntegrationsOut:
    return IntegrationsOut(settings=[IntegrationSettingOut.model_validate(vars(v)) for v in values])


def _box(state: State) -> SecretBox:
    assert state.box is not None
    return state.box


@router.get("/integrations", response_model=IntegrationsOut)
def integration_settings(ctx: CtxDep, state: State) -> IntegrationsOut:
    return _integrations(integrations.describe(ctx, state.settings, _box(state)))


@router.patch("/integrations", response_model=IntegrationsOut)
def change_integrations(body: IntegrationsIn, ctx: CtxDep, state: State) -> IntegrationsOut:
    values = integrations.update(ctx, state.settings, _box(state), body.changes)
    state.reload_metadata(ctx.db)
    return _integrations(values)


@router.post("/integrations/{provider}/check", response_model=IntegrationCheckOut)
def check_integration(
    provider: Literal["google_books", "open_library", "obalky_knih"], ctx: CtxDep, state: State
) -> IntegrationCheckOut:
    """Ask the catalogue for a well-known book, with the settings in force."""
    effective = integrations.effective(state.settings, ctx.db, _box(state))
    result = integrations.check(ctx, provider, effective, state.metadata.http)
    return IntegrationCheckOut(ok=result.ok, found=result.found, error=result.error)


# ---------------------------------------------------------------- drop-in folder


class DropinLibraryOut(BaseModel):
    id: uuid.UUID
    name: str


class DropinOut(BaseModel):
    enabled: bool
    directory: str
    available: bool
    """The folder exists (is mounted)."""
    writable: bool
    library_available: bool
    checked_at: datetime | None
    waiting: int
    """Files still being copied."""
    skipped: list[str]
    """Files of formats that are not supported; they stay where they are."""
    library_id: uuid.UUID | None
    libraries: list[DropinLibraryOut]
    """Libraries the administrator can choose from (those they are a member of)."""


class DropinIn(BaseModel):
    library_id: uuid.UUID


def _dropin(ctx: CtxDep, state: State) -> DropinOut:
    status = state.files.status if state.files else filejobs.DropinStatus()
    target = filejobs.dropin_library(ctx.db)
    root = state.settings.library_dir
    return DropinOut(
        enabled=state.settings.dropin_enabled,
        directory=str(state.settings.dropin_dir),
        available=state.settings.dropin_dir.is_dir(),
        writable=os.access(state.settings.dropin_dir, os.W_OK),
        library_available=root.is_dir() and os.access(root, os.W_OK),
        checked_at=status.checked_at,
        waiting=status.waiting,
        skipped=status.skipped,
        library_id=target.id if target else None,
        libraries=[
            DropinLibraryOut(id=lib.id, name=lib.name)
            for lib, _ in libraries.list_my_libraries(ctx)
        ],
    )


@router.get("/dropin", response_model=DropinOut)
def dropin(_: Admin, ctx: CtxDep, state: State) -> DropinOut:
    return _dropin(ctx, state)


@router.put("/dropin", response_model=DropinOut)
def set_dropin(body: DropinIn, _: Admin, ctx: CtxDep, state: State) -> DropinOut:
    """Which library files from the drop-in folder go to."""
    filejobs.set_dropin_library(ctx, body.library_id)
    return _dropin(ctx, state)
