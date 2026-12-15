"""Full export of a library (ZIP) and import of such an export as a new library."""

import os
import shutil
import tempfile
import uuid
from datetime import date
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ValidationError
from starlette.background import BackgroundTask

from polica.api import progress
from polica.api.deps import CtxDep, RequiredAuth, State
from polica.services import csv_import, transfer
from polica.services.context import Ctx, Role
from polica.services.errors import InvalidInput

# Imports answer with progress events when asked for (see polica.api.progress).
STREAMED: dict[int | str, dict[str, Any]] = {
    200: {"content": {"text/event-stream": {}}, "description": "With Accept: text/event-stream"}
}

exports = APIRouter(prefix="/libraries/{library_id}/export", tags=["export"])
imports = APIRouter(prefix="/libraries", tags=["export"])
csv_imports = APIRouter(prefix="/libraries/{library_id}/import/csv", tags=["export"])


@exports.get(
    "/library.zip",
    response_class=FileResponse,
    responses={200: {"content": {"application/zip": {}}}},
)
def export_library(library_id: uuid.UUID, ctx: CtxDep, state: State) -> FileResponse:
    """Everything in the library the caller can see, with images, as one ZIP."""
    fd, name = tempfile.mkstemp(dir=state.settings.data_dir, prefix=".export-", suffix=".zip")
    path = Path(name)
    try:
        with os.fdopen(fd, "wb") as f:
            transfer.export_library(ctx, state.settings, library_id, f)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return FileResponse(
        path,
        media_type="application/zip",
        filename=f"polica-export-{date.today().isoformat()}.zip",
        background=BackgroundTask(path.unlink, missing_ok=True),
    )


class ImportOut(BaseModel):
    library_id: uuid.UUID
    name: str
    counts: dict[str, int]
    skipped_media: int
    skipped_count: int
    skipped: list[str]


def _size(file: UploadFile) -> int:
    f = file.file
    f.seek(0, os.SEEK_END)
    size = f.tell()
    f.seek(0)
    return size


def _import_out(result: transfer.Imported) -> ImportOut:
    return ImportOut(
        library_id=result.library.id,
        name=result.library.name,
        counts=result.counts,
        skipped_media=result.skipped_media,
        skipped_count=result.skipped_count,
        skipped=result.skipped,
    )


@imports.post("/import", response_model=ImportOut, status_code=201, responses=STREAMED)
def import_library(
    request: Request,
    ctx: CtxDep,
    auth: RequiredAuth,
    state: State,
    file: Annotated[UploadFile, File()],
    name: Annotated[str | None, Form(max_length=200)] = None,
) -> Any:
    """Create a new library (owned by the caller) from a Polica export."""
    if _size(file) > state.settings.import_max_mb * 1024 * 1024:
        raise InvalidInput("the export is too large", code="import_too_large")
    if not progress.wants_stream(request):
        return _import_out(
            transfer.import_library(_import_ctx(ctx), state.settings, file.file, name=name)
        )
    # the upload is gone once the response starts: keep a copy for the import
    fd, temp = tempfile.mkstemp(dir=state.settings.data_dir, prefix=".import-", suffix=".zip")
    with os.fdopen(fd, "wb") as f:
        shutil.copyfileobj(file.file, f)

    def work(job: Ctx, report: progress.Progress) -> ImportOut:
        try:
            with open(temp, "rb") as source:
                return _import_out(
                    transfer.import_library(job, state.settings, source, name=name, progress=report)
                )
        finally:
            Path(temp).unlink(missing_ok=True)

    return progress.stream(state, auth, work, source="import")


def _import_ctx(ctx: Ctx) -> Ctx:
    ctx.actor.source = "import"
    return ctx


# --- CSV import --------------------------------------------------------------------


class CsvPreviewOut(BaseModel):
    encoding: str
    delimiter: str
    columns: list[str]
    rows: list[list[str]]
    total_rows: int
    suggested: dict[str, csv_import.Target]
    """Column index → suggested target field."""


class CsvRowError(BaseModel):
    row: int
    title: str
    code: Literal["no_title", "invalid"]
    fields: list[str]


class CsvImportOut(BaseModel):
    created: int
    duplicates: int
    unplaced: int
    error_count: int
    errors: list[CsvRowError]
    group_id: uuid.UUID | None
    dry_run: bool


def _csv_data(file: UploadFile) -> bytes:
    if _size(file) > csv_import.MAX_BYTES:
        raise InvalidInput("the file is too large", code="import_too_large")
    return file.file.read()


def _options(raw: str) -> csv_import.Options:
    try:
        return csv_import.Options.model_validate_json(raw or "{}")
    except ValidationError as e:
        raise InvalidInput("invalid options", errors=e.errors(include_url=False)) from e


@csv_imports.post("/preview", response_model=CsvPreviewOut)
def csv_preview(
    library_id: uuid.UUID,
    ctx: CtxDep,
    file: Annotated[UploadFile, File()],
    options: Annotated[str, Form(max_length=20000)] = "{}",
) -> CsvPreviewOut:
    """Columns, the first rows and a suggested mapping of a CSV file."""
    p = csv_import.preview(ctx, library_id, _csv_data(file), _options(options))
    return CsvPreviewOut(
        encoding=p.encoding,
        delimiter=p.delimiter,
        columns=p.columns,
        rows=p.rows,
        total_rows=p.total_rows,
        suggested=p.suggested,
    )


@csv_imports.post("", response_model=CsvImportOut, responses=STREAMED)
def csv_run(
    request: Request,
    library_id: uuid.UUID,
    ctx: CtxDep,
    auth: RequiredAuth,
    state: State,
    file: Annotated[UploadFile, File()],
    options: Annotated[str, Form(max_length=20000)] = "{}",
    dry_run: Annotated[bool, Form()] = False,
) -> Any:
    """Add the books of a CSV file (one undoable operation), or only check them."""
    data, opts = _csv_data(file), _options(options)
    if not progress.wants_stream(request):
        return _csv_out(
            csv_import.run(_import_ctx(ctx), library_id, data, opts, dry_run=dry_run), dry_run
        )
    ctx.require(library_id, Role.editor)
    csv_import.columns(opts)  # a missing title is a plain 422, not an event

    def work(job: Ctx, report: progress.Progress) -> CsvImportOut:
        result = csv_import.run(job, library_id, data, opts, dry_run=dry_run, progress=report)
        return _csv_out(result, dry_run)

    return progress.stream(state, auth, work, source="import")


def _csv_out(r: csv_import.Result, dry_run: bool) -> CsvImportOut:
    return CsvImportOut(
        created=r.created,
        duplicates=r.duplicates,
        unplaced=r.unplaced,
        error_count=r.error_count,
        errors=[
            CsvRowError(row=e.row, title=e.title, code=e.code, fields=e.fields) for e in r.errors
        ],
        group_id=r.group_id,
        dry_run=dry_run,
    )
