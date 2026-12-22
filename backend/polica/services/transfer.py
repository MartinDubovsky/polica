"""Full export of a library and import of such an export as a new library.

The export is a ZIP that stays readable without Polica:

    manifest.json        format, version, time, library, counts
    data/<entity>.json   records as the service layer sees them (id + fields)
    data/media.json      images: id, kind, original source
    csv/<entity>.csv     the same records as tables (nested values as JSON)
    media/<id>.webp      the images
    files/<id>.<format>  ebook and audiobook files, only when asked for

Exported are the shared records and the exporter's own personal ones (lists,
views, notes); other members' personal records, history, proposals, members
and calendar links are not. The exporter's own household person is marked, so
that after an import it is the importer's person again.

Import creates a new library owned by the importer and writes every record
through :func:`polica.services.entities.create` (validation, references,
history: the whole import is one operation that can be undone). Ids are new;
references are remapped. Images are decoded and re-encoded like uploads. The
archive is read defensively: only known names, size and count limits, no
extraction to disk.
"""

import csv
import hashlib
import io
import json
import shutil
import threading
import uuid
import zipfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any

from sqlalchemy import select

from polica import media as media_store
from polica.config import Settings
from polica.db import utcnow
from polica.files.probe import FileProblem, detect
from polica.models import Edition, Item, Library, Media, Person, Work
from polica.services import entities, files, libraries, reader
from polica.services.context import Ctx, Role
from polica.services.entities import EntitySpec
from polica.services.errors import Conflict, InvalidInput
from polica.version import get_version

FORMAT = "polica-library"
VERSION = 1
# Creation order: everything a record refers to comes before it.
ORDER = (
    "person",
    "creator",
    "series",
    "work",
    "edition",
    "room",
    "bookcase",
    "shelf",
    "shelf_photo",
    "item",
    "wish",
    "reading",
    "loan",
    "list",
    "view",
    "note",
)
# Fields pointing at things that are not exported (proposals).
DROP_FIELDS = {"shelf_photo": ("change_set_id",)}

MAX_ENTRIES = 200_000
MAX_TOTAL_BYTES = 8 * 1024**3
# All records together: they are in memory at once (a library of 20 000 books has about
# 60 MB). Many tiny objects cost far more memory than their text, so they count too.
MAX_JSON_BYTES = 128 * 1024**2
MAX_JSON_OBJECTS = 2_000_000
MAX_RATIO = 1000  # uncompressed / compressed, per entry
_one_import = threading.Semaphore(1)


# --- export --------------------------------------------------------------------------


def _records(ctx: Ctx, spec: EntitySpec, library_id: uuid.UUID) -> list[Any]:
    model: Any = spec.model
    stmt = select(model).where(model.library_id == library_id, model.deleted_at.is_(None))
    if spec.owner_field:
        owner = getattr(model, spec.owner_field)
        stmt = stmt.where((owner.is_(None)) | (owner == ctx.actor.user_id))
    return list(ctx.db.scalars(stmt.order_by(model.id)))


def _strings(value: Any) -> Iterator[str]:
    """Every string in a nested structure, dict keys included."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield str(k)
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)


def _csv(rows: list[dict[str, Any]]) -> bytes:
    columns: list[str] = []
    for row in rows:
        for key in row:
            if key not in columns:
                columns.append(key)
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\r\n")
    writer.writerow(columns)
    for row in rows:
        cells = []
        for c in columns:
            v = row.get(c)
            if v is None:
                cells.append("")
            elif isinstance(v, dict | list):
                cells.append(json.dumps(v, ensure_ascii=False))
            else:
                text = str(v)
                cells.append(f"'{text}" if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text)
        writer.writerow(cells)
    return ("﻿" + out.getvalue()).encode("utf-8")


def export_library(
    ctx: Ctx,
    settings: Settings,
    library_id: uuid.UUID,
    target: IO[bytes],
    *,
    include_files: bool = False,
) -> None:
    """Write the export ZIP of a library to ``target``."""
    ctx.require(library_id, Role.viewer)
    lib = ctx.db.get(Library, library_id)
    assert lib is not None
    data: dict[str, list[dict[str, Any]]] = {}
    for name in ORDER:
        spec = entities.get_spec(name)
        rows = []
        for obj in _records(ctx, spec, library_id):
            row = {"id": str(obj.id), **spec.snapshot(ctx, obj)}
            if name == "person" and isinstance(obj, Person) and obj.user_id == ctx.actor.user_id:
                row["exporter"] = True
            rows.append(row)
        data[name] = rows
    stored: list[tuple[str, Path]] = []
    if include_files:
        data["file"] = []
        for obj in _records(ctx, files.FILE, library_id):
            path = files.stored_path(settings, obj)
            if path.is_file():
                data["file"].append({"id": str(obj.id), **files.FILE.snapshot(ctx, obj)})
                stored.append((f"files/{obj.id}.{obj.format}", path))
        exported = {uuid.UUID(row["id"]) for row in data["file"]}
        data["progress"] = reader.export_rows(ctx, library_id, exported)

    library_media = {
        str(m.id): m for m in ctx.db.scalars(select(Media).where(Media.library_id == library_id))
    }
    used = {s for rows in data.values() for s in _strings(rows) if s in library_media}
    media_rows = [
        {"id": i, "kind": library_media[i].kind, "source_url": library_media[i].source_url}
        for i in sorted(used)
    ]

    manifest = {
        "format": FORMAT,
        "version": VERSION,
        "app_version": get_version(),
        "exported_at": utcnow().isoformat(),
        "library": {"name": lib.name, "description": lib.description, "timezone": lib.timezone},
        "counts": {name: len(rows) for name, rows in data.items()} | {"media": len(media_rows)},
    }
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        for name, rows in data.items():
            zf.writestr(f"data/{name}.json", json.dumps(rows, ensure_ascii=False, indent=1))
            if rows:
                zf.writestr(f"csv/{name}.csv", _csv(rows))
        zf.writestr("data/media.json", json.dumps(media_rows, ensure_ascii=False, indent=1))
        for media_id in sorted(used):
            path = media_store.media_path(settings, library_media[media_id], "full")
            if path.is_file():
                zf.write(path, f"media/{media_id}.webp", zipfile.ZIP_STORED)
        for arcname, path in stored:
            zf.write(path, arcname, zipfile.ZIP_STORED)


# --- import --------------------------------------------------------------------------


@dataclass
class Imported:
    library: Library
    counts: dict[str, int]
    skipped_media: int
    skipped: list[str]
    """Records that could not be imported (entity, old id, reason); the first 50."""
    skipped_count: int = 0


def _read(zf: zipfile.ZipFile, name: str, limit: int) -> bytes:
    """Read one entry, never more than ``limit`` bytes whatever its header says."""
    try:
        info = zf.getinfo(name)
    except KeyError:
        raise InvalidInput("the file is not a Polica export", code="import_invalid") from None
    if info.file_size > limit:
        raise InvalidInput("a file in the export is too large", code="import_too_large")
    with zf.open(info) as f:
        data = f.read(limit + 1)
    if len(data) > limit:
        raise InvalidInput("a file in the export is too large", code="import_too_large")
    return data


class _Json:
    """Reads the tables of an export within one budget for all of them."""

    def __init__(self, zf: zipfile.ZipFile) -> None:
        self.zf = zf
        self.bytes_left = MAX_JSON_BYTES
        self.objects_left = MAX_JSON_OBJECTS

    def __call__(self, name: str) -> Any:
        data = _read(self.zf, name, self.bytes_left)
        self.bytes_left -= len(data)
        self.objects_left -= data.count(b"{") + data.count(b"[")
        if self.objects_left < 0:
            raise InvalidInput("the export is too large", code="import_too_large")
        return _parse_json(data)


def _parse_json(data: bytes) -> Any:
    try:
        return json.loads(data)
    except (ValueError, UnicodeDecodeError, RecursionError) as e:
        raise InvalidInput("the file is not a Polica export", code="import_invalid") from e


def _check_archive(zf: zipfile.ZipFile) -> None:
    infos = zf.infolist()
    if len(infos) > MAX_ENTRIES:
        raise InvalidInput("too many files in the export", code="import_too_large")
    if sum(i.file_size for i in infos) > MAX_TOTAL_BYTES:
        raise InvalidInput("the export is too large", code="import_too_large")
    for i in infos:
        if i.file_size > MAX_RATIO * max(i.compress_size, 1) and i.file_size > 1024**2:
            raise InvalidInput("the export looks malformed", code="import_invalid")


def _remap(value: Any, ids: dict[str, str]) -> Any:
    if isinstance(value, str):
        return ids.get(value, value)
    if isinstance(value, dict):
        return {ids.get(str(k), k): _remap(v, ids) for k, v in value.items()}
    if isinstance(value, list):
        return [_remap(v, ids) for v in value]
    return value


def _text(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _is_uuid(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return True


def import_library(
    ctx: Ctx,
    settings: Settings,
    source: IO[bytes],
    *,
    name: str | None = None,
    progress: Callable[[int, int], None] | None = None,
) -> Imported:
    """Create a new library from an export. The caller commits (or rolls back).

    ``progress`` is called with (records done, all records) as the import goes on.
    One import runs at a time: each holds all its records in memory.
    """
    if not _one_import.acquire(blocking=False):
        raise Conflict("another import is running", code="import_busy")
    try:
        return _import_library(ctx, settings, source, name=name, progress=progress)
    finally:
        _one_import.release()


def _import_library(
    ctx: Ctx,
    settings: Settings,
    source: IO[bytes],
    *,
    name: str | None = None,
    progress: Callable[[int, int], None] | None = None,
) -> Imported:
    try:
        zf = zipfile.ZipFile(source)
    except (zipfile.BadZipFile, OSError) as e:
        raise InvalidInput("the file is not a Polica export", code="import_invalid") from e
    with zf:
        _check_archive(zf)
        read_json = _Json(zf)
        manifest = read_json("manifest.json")
        if not isinstance(manifest, dict) or manifest.get("format") != FORMAT:
            raise InvalidInput("the file is not a Polica export", code="import_invalid")
        if manifest.get("version") != VERSION:
            raise InvalidInput("unsupported export version", code="import_version")
        info = manifest.get("library") or {}
        lib = libraries.create_library(
            ctx,
            name=(name or str(info.get("name") or "")).strip()[:200] or "Polica",
            description=info.get("description")
            if isinstance(info.get("description"), str)
            else None,
        )
        me = ctx.db.scalar(
            select(Person.id).where(
                Person.library_id == lib.id, Person.user_id == ctx.actor.user_id
            )
        )
        ids: dict[str, str] = {}
        new_ids: set[str] = set()
        skipped_records: list[str] = []
        skipped_count = 0

        skipped = 0
        media_rows = read_json("data/media.json") if "data/media.json" in zf.namelist() else []
        if not isinstance(media_rows, list):
            media_rows = []
        tables: dict[str, Any] = {
            entity: read_json(f"data/{entity}.json")
            for entity in ORDER
            if f"data/{entity}.json" in zf.namelist()
        }
        total = len(media_rows) + sum(len(t) for t in tables.values() if isinstance(t, list))
        handled = 0

        def step() -> None:
            nonlocal handled
            handled += 1
            if progress:
                progress(handled, total)

        for row in media_rows:
            step()
            if not isinstance(row, dict) or not _is_uuid(row.get("id")):
                continue
            try:
                raw = _read(zf, f"media/{row['id']}.webp", media_store.MAX_UPLOAD_BYTES)
                stored = media_store.store_image(
                    ctx.db,
                    settings,
                    library_id=lib.id,
                    kind=str(row.get("kind")),
                    data=raw,
                    source_url=row.get("source_url")
                    if isinstance(row.get("source_url"), str)
                    else None,
                )
            except InvalidInput:
                skipped += 1
                continue
            ids[row["id"]] = str(stored.id)
            new_ids.add(str(stored.id))

        counts: dict[str, int] = {}
        for entity in ORDER:
            if entity == "note" and "data/file.json" in zf.namelist():
                # highlights point into files, so these come first
                taken, missed = _import_files(
                    ctx, settings, lib.id, zf, read_json("data/file.json"), ids
                )
                counts["file"] = taken
                skipped_count += len(missed)
                skipped_records += missed[: 50 - len(skipped_records)]
                if "data/progress.json" in zf.namelist():
                    reader.import_rows(ctx, lib.id, read_json("data/progress.json"), ids)
            if entity not in tables:
                continue
            rows = tables[entity]
            if not isinstance(rows, list):
                raise InvalidInput("the file is not a Polica export", code="import_invalid")
            spec = entities.get_spec(entity)
            done = 0
            for row in rows:
                step()
                if not isinstance(row, dict) or not _is_uuid(row.get("id")):
                    raise InvalidInput("the file is not a Polica export", code="import_invalid")
                old = row["id"]
                if entity == "person" and row.get("exporter") and me is not None:
                    ids[old] = str(me)
                    new_ids.add(str(me))
                    continue
                fields = {
                    k: v
                    for k, v in row.items()
                    if k not in ("id", "exporter") and k not in DROP_FIELDS.get(entity, ())
                }
                anchor = fields.get("anchor")
                if isinstance(anchor, dict) and anchor.get("file_id") not in ids:
                    fields["anchor"] = None  # the file was not exported
                fields = _remap(fields, ids)
                # a reference to something that was not exported (or an image that
                # could not be read) is dropped rather than failing the import
                for key, value in list(fields.items()):
                    if key.endswith("_id") and _is_uuid(value) and value not in new_ids:
                        fields[key] = None
                try:
                    with ctx.db.begin_nested():
                        obj = entities.create(ctx, spec, lib.id, fields)
                except InvalidInput as e:
                    # e.g. a copy of an edition that could not be imported
                    skipped_count += 1
                    if len(skipped_records) < 50:
                        skipped_records.append(f"{entity} {old}: {e}")
                    continue
                ids[old] = str(obj.id)
                new_ids.add(str(obj.id))
                done += 1
            counts[entity] = done
    return Imported(
        library=lib,
        counts=counts,
        skipped_media=skipped,
        skipped=skipped_records,
        skipped_count=skipped_count,
    )


def _import_files(
    ctx: Ctx,
    settings: Settings,
    library_id: uuid.UUID,
    zf: zipfile.ZipFile,
    rows: Any,
    ids: dict[str, str],
) -> tuple[int, list[str]]:
    """Ebook and audiobook files of an export: unpacked one by one under names of our
    own, checked against their size and hash, then put into the library."""
    if not isinstance(rows, list):
        raise InvalidInput("the file is not a Polica export", code="import_invalid")
    root = files.library_root(settings)
    folder = root / files.INCOMING / str(library_id)
    folder.mkdir(parents=True, exist_ok=True)

    def clean() -> None:
        shutil.rmtree(folder, ignore_errors=True)

    files.after_commit(ctx.db, clean)
    files.after_rollback(ctx.db, clean)
    works: dict[uuid.UUID, dict[uuid.UUID, Path]] = {}
    missed: list[str] = []
    for row in rows:
        if not isinstance(row, dict) or not _is_uuid(row.get("id")):
            raise InvalidInput("the file is not a Polica export", code="import_invalid")
        old = row["id"]
        fields = {k: v for k, v in row.items() if k != "id"}
        fields["item_id"] = ids.get(str(row.get("item_id")))
        staged = folder / old
        try:
            _unpack(zf, f"files/{old}.{row.get('format')}", staged, row)
            if detect(staged) != row.get("format"):
                raise InvalidInput("unexpected format")
            with ctx.db.begin_nested():
                file = entities.create(ctx, files.FILE, library_id, fields)
        except (InvalidInput, FileProblem) as e:
            missed.append(f"file {old}: {e}")
            continue
        item = ctx.db.get(Item, file.item_id)
        edition = ctx.db.get(Edition, item.edition_id) if item else None
        assert edition is not None
        ids[old] = str(file.id)
        works.setdefault(edition.works[0].work_id, {})[file.id] = staged
    for work_id, new in works.items():
        work = ctx.db.get(Work, work_id)
        assert work is not None
        files.place(ctx, settings, work, new)
    return sum(len(w) for w in works.values()), missed


def _unpack(zf: zipfile.ZipFile, name: str, target: Path, row: dict[str, Any]) -> None:
    size = row.get("size_bytes")
    info = zf.NameToInfo.get(name)
    if info is None or not isinstance(size, int) or info.file_size != size:
        raise InvalidInput("missing or incomplete file")
    digest, written = hashlib.sha256(), 0
    with zf.open(info) as source, target.open("wb") as out:
        while chunk := source.read(1 << 20):
            written += len(chunk)
            if written > size:
                raise InvalidInput("a file in the export is too large")
            digest.update(chunk)
            out.write(chunk)
    if digest.hexdigest() != row.get("sha256"):
        raise InvalidInput("damaged file")


def write_export(ctx: Ctx, settings: Settings, library_id: uuid.UUID, path: Path) -> None:
    with path.open("wb") as f:
        export_library(ctx, settings, library_id, f)
