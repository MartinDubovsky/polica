"""Ebook and audiobook files: uploads, the import queue, reading a file, settings.

Editing, trash and undo of single files use the generic ``/files`` routes; this
router is included before them."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict, Field

from polica import filejobs
from polica.api.browse import WorkCard
from polica.api.deps import CtxDep, State
from polica.files import names
from polica.media import thumbnail_webp
from polica.models import FileImport, Work
from polica.services import browse, file_imports, files
from polica.services.context import Role
from polica.services.errors import Conflict, InvalidInput, NotFound, Unavailable

router = APIRouter(prefix="/libraries/{library_id}", tags=["files"])

Status = Literal["uploading", "pending", "processing", "review", "duplicate", "failed", "done"]


class ImportFileOut(BaseModel):
    name: str
    size: int
    format: str | None = None
    title: str | None = None
    duration: float | None = None


class FoundOut(BaseModel):
    """What was read from the file and found in the catalogues."""

    title: str | None = None
    subtitle: str | None = None
    authors: list[str] = Field(default_factory=list)
    translators: list[str] = Field(default_factory=list)
    narrators: list[str] = Field(default_factory=list)
    publisher: str | None = None
    year: int | None = None
    language: str | None = None
    description: str | None = None
    series: str | None = None
    series_position: float | None = None
    isbn: str | None = None
    page_count: int | None = None
    duration: float | None = None
    cover: bool = False


class FileImportOut(BaseModel):
    id: uuid.UUID
    source: Literal["upload", "dropin"]
    status: Status
    reason: str | None
    label: str
    created_at: datetime
    updated_at: datetime
    files: list[ImportFileOut]
    found: FoundOut
    candidates: list[WorkCard]
    work: WorkCard | None  # the finished import's book
    group_id: uuid.UUID | None


class ImportsOut(BaseModel):
    imports: list[FileImportOut]
    max_file_bytes: int
    chunk_bytes: int
    available: bool
    """The library directory can be written to."""


class WaitingOut(BaseModel):
    waiting: int


class NewImport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    files: Annotated[list[file_imports.NewFile], Field(min_length=1, max_length=500)]
    work_id: uuid.UUID | None = None


class ReceivedOut(BaseModel):
    received: int


class FileSettingsOut(BaseModel):
    folder: str
    folder_template: str
    name_template: str
    auto_add: bool
    list_id: uuid.UUID | None
    dropin: bool
    """Files from the drop-in folder come to this library."""


def _out(ctx: Any, rows: list[FileImport]) -> list[FileImportOut]:
    wanted = {uuid.UUID(c) for r in rows for c in r.candidates}
    wanted |= {r.result_work_id for r in rows if r.result_work_id}
    works = [
        w
        for i in wanted
        if (w := ctx.db.get(Work, i)) is not None
        and w.deleted_at is None
        and w.library_id == rows[0].library_id
    ]
    cards = {
        c.id: WorkCard.model_validate(c, from_attributes=True) for c in browse.cards(ctx, works)
    }
    known = FoundOut.model_fields
    return [
        FileImportOut(
            id=r.id,
            source=r.source,
            status=r.status,
            reason=r.reason,
            label=r.label,
            created_at=r.created_at,
            updated_at=r.updated_at,
            files=[ImportFileOut.model_validate(f) for f in r.files],
            found=FoundOut.model_validate({k: v for k, v in r.found.items() if k in known}),
            candidates=[cards[i] for c in r.candidates if (i := uuid.UUID(c)) in cards],
            work=cards.get(r.result_work_id) if r.result_work_id else None,
            group_id=r.group_id,
        )
        for r in rows
    ]


def _one(ctx: Any, row: FileImport) -> FileImportOut:
    return _out(ctx, [row])[0]


def _wake(state: State) -> None:
    if state.files is not None:
        state.files.wake()


@router.get("/file-imports", response_model=ImportsOut)
def list_imports(library_id: uuid.UUID, ctx: CtxDep, state: State) -> ImportsOut:
    rows = file_imports.list_imports(ctx, library_id)
    try:
        files.library_root(state.settings)
        available = True
    except Unavailable:
        available = False
    return ImportsOut(
        imports=_out(ctx, rows) if rows else [],
        max_file_bytes=state.settings.file_max_mb * 1024 * 1024,
        chunk_bytes=file_imports.MAX_CHUNK,
        available=available,
    )


@router.get("/file-imports/waiting", response_model=WaitingOut)
def waiting(library_id: uuid.UUID, ctx: CtxDep) -> WaitingOut:
    """How many files need a decision (shown as a badge)."""
    return WaitingOut(waiting=file_imports.waiting_count(ctx, library_id))


@router.post("/file-imports", response_model=FileImportOut, status_code=201)
def start_import(library_id: uuid.UUID, body: NewImport, ctx: CtxDep, state: State) -> Any:
    """Announce an ebook, or all files of one audiobook. The contents follow in chunks
    (a proxy in front of the server may limit the size of one request)."""
    row = file_imports.start(ctx, state.settings, library_id, body.files, work_id=body.work_id)
    return _one(ctx, row)


@router.put(
    "/file-imports/{import_id}/files/{index}",
    response_model=ReceivedOut,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/octet-stream": {"schema": {"type": "string"}}},
        }
    },
)
async def upload_chunk(
    library_id: uuid.UUID,
    import_id: uuid.UUID,
    index: int,
    request: Request,
    ctx: CtxDep,
    state: State,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ReceivedOut:
    """The next part of a file. ``offset`` must be what the server already has; after an
    error the answer says how much that is, so the upload can go on."""
    path, size = await run_in_threadpool(
        file_imports.upload_target, ctx, state.settings, library_id, import_id, index
    )
    have = file_imports.received(path)
    if offset != have:
        raise Conflict("wrong offset", code="wrong_offset", received=have)
    written = 0
    # not truncated: the offset is the current end of the file
    with path.open("r+b" if path.exists() else "xb") as f:
        f.seek(offset)
        async for part in request.stream():
            written += len(part)
            if written > file_imports.MAX_CHUNK or offset + written > size:
                f.truncate(offset)
                raise InvalidInput("the part is too large", code="file_too_large")
            await run_in_threadpool(f.write, part)
    return ReceivedOut(received=offset + written)


@router.post("/file-imports/{import_id}/finish", response_model=FileImportOut)
def finish_import(
    library_id: uuid.UUID, import_id: uuid.UUID, ctx: CtxDep, state: State
) -> FileImportOut:
    row = file_imports.finish(ctx, state.settings, library_id, import_id)
    files.after_commit(ctx.db, lambda: _wake(state))
    return _one(ctx, row)


@router.post("/file-imports/{import_id}/accept", response_model=FileImportOut)
def accept_import(
    library_id: uuid.UUID,
    import_id: uuid.UUID,
    body: file_imports.Choice,
    ctx: CtxDep,
    state: State,
) -> FileImportOut:
    """Take a waiting file in: to an existing book (``work_id``) or as a new one."""
    return _one(ctx, file_imports.accept(ctx, state.settings, library_id, import_id, body))


@router.post("/file-imports/{import_id}/retry", response_model=FileImportOut)
def retry_import(
    library_id: uuid.UUID, import_id: uuid.UUID, ctx: CtxDep, state: State
) -> FileImportOut:
    row = file_imports.retry(ctx, library_id, import_id)
    files.after_commit(ctx.db, lambda: _wake(state))
    return _one(ctx, row)


@router.delete("/file-imports/{import_id}", status_code=204)
def discard_import(library_id: uuid.UUID, import_id: uuid.UUID, ctx: CtxDep, state: State) -> None:
    file_imports.discard(ctx, state.settings, library_id, import_id)


@router.get(
    "/file-imports/{import_id}/cover",
    response_class=Response,
    responses={200: {"content": {"image/webp": {}}}},
)
def import_cover(
    library_id: uuid.UUID, import_id: uuid.UUID, ctx: CtxDep, state: State
) -> Response:
    file_imports.load(ctx, library_id, import_id)
    path = file_imports.cover_path(state.settings, import_id)
    if not path.is_file():
        raise NotFound("cover not found")
    return Response(
        thumbnail_webp(path.read_bytes()),
        media_type="image/webp",
        headers={"Cache-Control": "private, max-age=3600"},
    )


# ---------------------------------------------------------------- stored files


@router.get("/files/{file_id}/content", response_class=FileResponse)
def file_content(
    library_id: uuid.UUID, file_id: uuid.UUID, ctx: CtxDep, state: State
) -> FileResponse:
    """The file itself (also in parts, for the audio player)."""
    file, path = files.open_file(ctx, state.settings, library_id, file_id)
    # Always a download: a book must never run as a page of this site. The reader and
    # the player load it from the app, where the header does not matter.
    return FileResponse(
        path,
        media_type=files.MIME[file.format],
        filename=path.name,
        headers={
            # the contents under one id never change
            "Cache-Control": "private, max-age=31536000, immutable",
            "Content-Security-Policy": "default-src 'none'; sandbox",
        },
    )


@router.delete("/files/{file_id}/purge", status_code=204)
def purge_file(library_id: uuid.UUID, file_id: uuid.UUID, ctx: CtxDep, state: State) -> None:
    """Delete a file that is in the trash for good, on disk too."""
    files.purge(ctx, state.settings, library_id, file_id)


# ---------------------------------------------------------------- settings


def _settings_out(ctx: Any, library_id: uuid.UUID) -> FileSettingsOut:
    row = files.settings_of(ctx.db, library_id)
    target = filejobs.dropin_library(ctx.db)
    return FileSettingsOut(
        folder=row.folder,
        folder_template=row.folder_template or names.DEFAULT_FOLDER,
        name_template=row.name_template or names.DEFAULT_NAME,
        auto_add=row.auto_add,
        list_id=row.list_id,
        dropin=target is not None and target.id == library_id,
    )


@router.get("/file-settings", response_model=FileSettingsOut)
def file_settings(library_id: uuid.UUID, ctx: CtxDep) -> FileSettingsOut:
    ctx.require(library_id, Role.editor)
    return _settings_out(ctx, library_id)


@router.patch("/file-settings", response_model=FileSettingsOut)
def change_file_settings(
    library_id: uuid.UUID, body: files.FileSettingsUpdate, ctx: CtxDep, state: State
) -> FileSettingsOut:
    """Templates of folders and names (null = the default), automatic adding, the list
    new books go to. Changed templates move the files in the background."""
    files.update_settings(ctx, library_id, body.model_dump(exclude_unset=True))
    files.after_commit(ctx.db, lambda: _wake(state))
    return _settings_out(ctx, library_id)
