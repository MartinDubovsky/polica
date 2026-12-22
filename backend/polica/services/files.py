"""Files of digital copies: records, their place on disk, settings.

The library directory stays readable without the app (plan, section 10):

    <library dir>/[<library>/]Author/Title (year)/Title - Author.epub
                                              cover.jpg
                                              metadata.json

One folder belongs to one work. When a title, an author or a cover changes, the
files job calls :func:`refresh_work`, which moves the files and rewrites
``metadata.json``. Files the app did not put there are never touched or
overwritten. New files wait in ``<library dir>/.incoming`` until they are taken in
(:mod:`polica.services.file_imports`).
"""

import json
import logging
import os
import re
import shutil
import threading
import uuid
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Annotated, Any, Literal
from weakref import WeakKeyDictionary

from PIL import Image
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import Engine, event, inspect, select, update
from sqlalchemy.orm import Session, SessionTransaction

from polica import media as media_store
from polica import search
from polica.config import Settings
from polica.files import names
from polica.files.probe import AUDIO
from polica.models import (
    Creator,
    Edition,
    EditionWork,
    FileSettings,
    Item,
    ItemFile,
    Library,
    Media,
    Series,
    Work,
    WorkList,
)
from polica.services import catalog, entities
from polica.services.context import Ctx, Role
from polica.services.entities import EntitySpec, Reference
from polica.services.errors import Conflict, InvalidInput, NotFound, Unavailable
from polica.version import get_version

log = logging.getLogger(__name__)

INCOMING = ".incoming"
METADATA = "metadata.json"
COVER = "cover.jpg"
APP = "Polica"
MIME = {
    "epub": "application/epub+zip",
    "pdf": "application/pdf",
    "mp3": "audio/mpeg",
    "m4b": "audio/mp4",
}

FileFormat = Literal["epub", "pdf", "mp3", "m4b"]
Title = Annotated[str, StringConstraints(max_length=500)]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Chapter(_In):
    title: Annotated[str, StringConstraints(max_length=300)] = ""
    start: Annotated[float, Field(ge=0)]


class FileUpdate(_In):
    item_id: uuid.UUID | None = None
    title: Title | None = None
    position: Annotated[int, Field(ge=0, le=100_000)] | None = None


class FileCreate(FileUpdate):
    item_id: uuid.UUID
    position: Annotated[int, Field(ge=0, le=100_000)] = 0
    format: FileFormat
    size_bytes: Annotated[int, Field(ge=0)]
    sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    original_name: Annotated[str, StringConstraints(max_length=300)] | None = None
    page_count: Annotated[int, Field(ge=0)] | None = None
    duration_seconds: Annotated[float, Field(ge=0)] | None = None
    chapters: Annotated[list[Chapter], Field(max_length=5000)] = Field(default_factory=list)


def _validate(ctx: Ctx, library_id: uuid.UUID, data: dict[str, Any], obj: Any) -> None:
    if data.get("item_id") is not None:
        item = ctx.db.get(Item, uuid.UUID(str(data["item_id"])))
        if item is None or item.kind != "digital":
            raise InvalidInput("files belong to digital copies", field="item_id")


# Records are created only by the import queue, never from a request: there is no
# generic create route and no proposal for files.
FILE: EntitySpec = entities.register(
    EntitySpec(
        "file",
        ItemFile,
        FileCreate,
        FileUpdate,
        references={"item_id": Reference("item")},
        validate=_validate,
    )
)

_previous_item_dependants = catalog.ITEM.dependants


def _item_dependants(ctx: Ctx, item: Any) -> list[tuple[EntitySpec, Any]]:
    files = ctx.db.scalars(
        select(ItemFile).where(ItemFile.item_id == item.id, ItemFile.deleted_at.is_(None))
    )
    previous = _previous_item_dependants(ctx, item) if _previous_item_dependants else []
    return [*previous, *((FILE, f) for f in files)]


catalog.ITEM.dependants = _item_dependants


# ---------------------------------------------------------------- transactions and disk


def after_commit(db: Session, action: Callable[[], None]) -> None:
    """Run ``action`` once the current transaction is committed (never after a rollback)."""
    _hooks(db)["commit"].append(action)


def after_rollback(db: Session, action: Callable[[], None]) -> None:
    _hooks(db)["rollback"].append(action)


def _hooks(db: Session) -> dict[str, list[Callable[[], None]]]:
    hooks: dict[str, list[Callable[[], None]]] = db.info.setdefault(
        "file_hooks", {"commit": [], "rollback": []}
    )
    return hooks


def _run(db: Session, kind: str) -> None:
    for action in db.info.pop("file_hooks", {}).get(kind, []):
        try:
            action()
        except OSError:
            log.exception("a file operation after the transaction failed")


@event.listens_for(Session, "after_commit")
def _committed(db: Session) -> None:
    if not db.in_nested_transaction():
        _run(db, "commit")


@event.listens_for(Session, "after_soft_rollback")
def _rolled_back(db: Session, previous: SessionTransaction) -> None:
    if not previous.nested:
        _run(db, "rollback")


# Works whose folder may need an update, per database; filled on commit.
_changed: WeakKeyDictionary[Engine, set[uuid.UUID]] = WeakKeyDictionary()
_changed_lock = threading.Lock()


def _works_changed(db: Session, works: set[uuid.UUID]) -> None:
    engine = db.get_bind()

    def remember() -> None:
        with _changed_lock:
            _changed.setdefault(engine, set()).update(works)  # type: ignore[arg-type]

    after_commit(db, remember)


search.changed_hooks.append(_works_changed)


@event.listens_for(Session, "after_flush")
def _note_items(db: Session, _ctx: Any) -> None:
    """Remember the editions whose copies or files changed (also the previous edition
    of a copy that moved to another one)."""
    editions: set[uuid.UUID] = db.info.setdefault("file_editions", set())
    for obj in [*db.new, *db.dirty, *db.deleted]:
        if isinstance(obj, ItemFile):
            for value in _values_of(obj, "item_id"):
                if (item := db.get(Item, value)) is not None:
                    editions.add(item.edition_id)
        elif isinstance(obj, Item) and obj.kind == "digital":
            editions.update(_values_of(obj, "edition_id"))


def _values_of(obj: Any, key: str) -> list[uuid.UUID]:
    history = inspect(obj).attrs[key].history
    return [v for v in [*history.added, *history.unchanged, *history.deleted] if v is not None]


@event.listens_for(Session, "before_commit")
def _items_changed(db: Session) -> None:
    if db.in_nested_transaction():
        return
    db.flush()
    editions: set[uuid.UUID] = db.info.pop("file_editions", set())
    if editions:
        stmt = select(EditionWork.work_id).where(
            EditionWork.edition_id.in_(editions), EditionWork.position == 0
        )
        _works_changed(db, set(db.scalars(stmt)))


def take_changed(engine: Engine) -> set[uuid.UUID]:
    with _changed_lock:
        return _changed.pop(engine, set())


# ---------------------------------------------------------------- settings of a library


class FileSettingsUpdate(_In):
    folder_template: Annotated[str, StringConstraints(max_length=300)] | None = None
    name_template: Annotated[str, StringConstraints(max_length=300)] | None = None
    auto_add: bool | None = None
    list_id: uuid.UUID | None = None


def settings_of(db: Session, library_id: uuid.UUID) -> FileSettings:
    """The library's settings; created with a free folder name on first use.

    The first library keeps its files directly in the library directory, every
    other one in a folder named after it, so that libraries never mix."""
    row = db.get(FileSettings, library_id)
    if row is not None:
        return row
    taken = {f.casefold() for f in db.scalars(select(FileSettings.folder))}
    folder = ""
    if "" in taken:
        lib = db.get(Library, library_id)
        base = names.clean_name(lib.name if lib else "", 80) or "Library"
        folder, n = base, 2
        while folder.casefold() in taken:
            folder, n = f"{base} ({n})", n + 1
    row = FileSettings(library_id=library_id, folder=folder, auto_add=True)
    db.add(row)
    db.flush()
    return row


def update_settings(ctx: Ctx, library_id: uuid.UUID, data: dict[str, Any]) -> FileSettings:
    ctx.require(library_id, Role.manager)
    row = settings_of(ctx.db, library_id)
    clean = entities._parse(FileSettingsUpdate, data, partial=True)
    for key, folders in (("folder_template", True), ("name_template", False)):
        if key in clean:
            value = (clean[key] or "").strip() or None
            if value and not names.check_template(value, folders=folders):
                raise InvalidInput("invalid template", field=key, code="invalid_template")
            clean[key] = value
    if clean.get("list_id") is not None:
        target = ctx.db.get(WorkList, clean["list_id"])
        if (
            target is None
            or target.library_id != library_id
            or target.deleted_at is not None
            or target.owner_user_id is not None  # a personal list is not for everyone
        ):
            raise InvalidInput("referenced record not found", field="list_id", entity="list")
    if "auto_add" in clean and clean["auto_add"] is None:
        del clean["auto_add"]
    moved = {k: clean[k] for k in ("folder_template", "name_template") if k in clean}
    if any(getattr(row, k) != v for k, v in moved.items()):
        _works_changed(ctx.db, works_with_files(ctx.db, library_id))
    for key, value in clean.items():
        setattr(row, key, value)
    ctx.db.flush()
    return row


# ---------------------------------------------------------------- where files belong


def library_root(settings: Settings) -> Path:
    root = settings.library_dir
    if not root.is_dir() or not os.access(root, os.W_OK):
        raise Unavailable("the library directory is not available", code="library_dir_unavailable")
    return root


def works_with_files(db: Session, library_id: uuid.UUID | None = None) -> set[uuid.UUID]:
    stmt = (
        select(EditionWork.work_id)
        .join(Item, Item.edition_id == EditionWork.edition_id)
        .join(ItemFile, ItemFile.item_id == Item.id)
        .where(EditionWork.position == 0)
    )
    if library_id is not None:
        stmt = stmt.where(ItemFile.library_id == library_id)
    return set(db.scalars(stmt.distinct()))


def _rows(db: Session, work_id: uuid.UUID) -> list[tuple[ItemFile, Item, Edition]]:
    """Every file kept in the folder of a work (trashed ones too), in a stable order.

    An edition with several works (an omnibus) lives with its first work."""
    return [
        (f, i, e)
        for f, i, e in db.execute(
            select(ItemFile, Item, Edition)
            .join(Item, Item.id == ItemFile.item_id)
            .join(Edition, Edition.id == Item.edition_id)
            .join(EditionWork, EditionWork.edition_id == Edition.id)
            .where(EditionWork.work_id == work_id, EditionWork.position == 0)
            .order_by(Item.id, ItemFile.position, ItemFile.id)
        )
    ]


def files_of_work(ctx: Ctx, library_id: uuid.UUID, work_id: uuid.UUID) -> list[ItemFile]:
    """The files a reader sees on the page of a book."""
    entities.load(ctx, catalog.WORK, library_id, work_id)
    return list(
        ctx.db.scalars(
            select(ItemFile)
            .join(Item, Item.id == ItemFile.item_id)
            .join(Edition, Edition.id == Item.edition_id)
            .join(EditionWork, EditionWork.edition_id == Edition.id)
            .where(
                EditionWork.work_id == work_id,
                ItemFile.library_id == library_id,
                ItemFile.deleted_at.is_(None),
                Item.deleted_at.is_(None),
                Edition.deleted_at.is_(None),
            )
            .order_by(Item.id, ItemFile.position, ItemFile.id)
        )
    )


def _authors(db: Session, work: Work) -> list[str]:
    ids = [c.creator_id for c in work.contributors if c.role == "author"]
    found = {c.id: c.name for c in db.scalars(select(Creator).where(Creator.id.in_(ids)))}
    return [found[i] for i in ids if i in found]


def _values(db: Session, work: Work, edition: Edition | None) -> dict[str, str]:
    authors = _authors(db, work)
    series = db.get(Series, work.series_id) if work.series_id else None
    position = work.series_position
    year = work.first_published_year or (edition.published_year if edition else None)
    return {
        # more than two names make a folder nobody can read
        "author": ", ".join(authors) if len(authors) <= 2 else f"{authors[0]} +{len(authors) - 1}",
        "title": work.title,
        "year": str(year) if year else "",
        "series": series.name if series else "",
        "series_position": f"{position:g}" if position is not None else "",
        "language": (edition.language if edition else None) or work.original_language or "",
        "publisher": (edition.publisher if edition else None) or "",
    }


def _foreign_paths(db: Session, folder: str, own: set[uuid.UUID]) -> bool:
    """Is the folder used by the files of another work?"""
    prefix = folder + "/"
    stmt = select(ItemFile.id).where(
        ItemFile.path >= prefix, ItemFile.path < folder + chr(ord("/") + 1)
    )
    return any(i not in own for i in db.scalars(stmt))


def layout(db: Session, settings: Settings, work: Work) -> dict[uuid.UUID, str]:
    """Where every file of a work should be, relative to the library directory."""
    rows = _rows(db, work.id)
    conf = settings_of(db, work.library_id)
    own = {f.id for f, _, _ in rows}
    first = rows[0][2] if rows else None
    values = _values(db, work, first)
    base = PurePosixPath(conf.folder) if conf.folder else PurePosixPath()
    if not values["author"]:
        values["author"] = "_"
    wanted = str(base / names.fill(conf.folder_template or names.DEFAULT_FOLDER, values))
    folder, n = wanted, 2
    while _foreign_paths(db, folder, own):
        folder, n = f"{wanted} ({n})", n + 1
    values["author"] = "" if values["author"] == "_" else values["author"]

    current = {f.path for f, _, _ in rows if f.path}
    tracks: dict[uuid.UUID, int] = {}
    for f, _, _ in rows:
        if f.format in AUDIO:
            tracks[f.item_id] = tracks.get(f.item_id, 0) + 1
    seen: dict[uuid.UUID, int] = {}
    used: set[str] = set()
    out: dict[uuid.UUID, str] = {}
    for f, item, edition in rows:
        own_values = {**_values(db, work, edition), "author": values["author"]}
        stem = str(names.fill(conf.name_template or names.DEFAULT_NAME, own_values))
        if f.format in AUDIO and tracks[item.id] > 1:
            seen[item.id] = seen.get(item.id, 0) + 1
            stem += f" - {seen[item.id]:0{max(2, len(str(tracks[item.id])))}d}"
        n = 1
        while True:
            path = f"{folder}/{stem}{f' ({n})' if n > 1 else ''}.{f.format}"
            taken = path.casefold() in used
            # a file somebody else put there is left alone
            if not taken and path not in current and path != f.path:
                taken = (settings.library_dir / path).exists()
            if not taken:
                break
            n += 1
        used.add(path.casefold())
        out[f.id] = path
    return out


# ---------------------------------------------------------------- moving files


def stored_path(settings: Settings, file: ItemFile) -> Path:
    try:
        return names.inside(settings.library_dir, file.path)
    except ValueError:
        raise NotFound("file missing", code="file_missing") from None


def _set_path(db: Session, file: ItemFile, path: str) -> None:
    # The place on disk is not a change of the record: the version stays.
    db.execute(
        update(ItemFile)
        .where(ItemFile.id == file.id)
        .values(path=path, updated_at=ItemFile.updated_at)
        .execution_options(synchronize_session=False)
    )
    db.expire(file, ["path"])


def _link_or_copy(source: Path, target: Path) -> None:
    """Give a file a second name; never overwrites."""
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(source, target)
    except FileExistsError:
        raise
    except OSError:  # a file system without hard links
        with source.open("rb") as src, target.open("xb") as dst:
            shutil.copyfileobj(src, dst, 1 << 20)


def place(ctx: Ctx, settings: Settings, work: Work, staged: dict[uuid.UUID, Path]) -> None:
    """Put new files into the library. The staged originals stay until the caller's
    transaction commits; after a rollback the new names are removed again."""
    root = library_root(settings)
    ctx.db.flush()
    paths = layout(ctx.db, settings, work)
    for file_id, source in staged.items():
        target = names.inside(root, paths[file_id])
        _link_or_copy(source, target)
        after_rollback(ctx.db, lambda t=target: _remove(root, t))  # type: ignore[misc]
        file = ctx.db.get(ItemFile, file_id)
        assert file is not None
        _set_path(ctx.db, file, paths[file_id])


def _remove(root: Path, path: Path) -> None:
    path.unlink(missing_ok=True)
    _tidy(root, path.parent)


def _ours(folder: Path) -> bool:
    """Did the app write the ``metadata.json`` in this folder?"""
    try:
        data = json.loads((folder / METADATA).read_text(encoding="utf-8"))
    except OSError, ValueError:
        return False
    return isinstance(data, dict) and data.get("app") == APP


def _tidy(root: Path, folder: Path) -> None:
    """Remove a folder that holds no book any more, and its empty parents."""
    root = root.resolve()
    folder = folder.resolve()
    if folder == root or not folder.is_relative_to(root) or not folder.is_dir():
        return
    left = {p.name for p in folder.iterdir()}
    if left and left <= {METADATA, COVER} and _ours(folder):
        for name in left:
            (folder / name).unlink(missing_ok=True)
        left = set()
    while not left and folder != root:
        folder.rmdir()
        folder = folder.parent
        left = {p.name for p in folder.iterdir()}


def refresh_work(db: Session, settings: Settings, work_id: uuid.UUID) -> bool:
    """Bring the folder of a work up to date; commits. True when a file was moved."""
    work = db.get(Work, work_id)
    if work is None or work.deleted_at is not None:
        return False
    rows = _rows(db, work_id)
    if not rows:
        return False
    root = library_root(settings)
    paths = layout(db, settings, work)
    moves: list[tuple[ItemFile, Path, Path, Path]] = []
    for f, _, _ in rows:
        target = names.inside(root, paths[f.id])
        waiting = target.with_name(f".{f.id}.{f.format}")
        source = names.inside(root, f.path) if f.path else target
        if not source.is_file():
            # interrupted while moving: the file already has its new or waiting name
            found = next(
                (p for p in (waiting, target) if p.is_file() and p.stat().st_size == f.size_bytes),
                None,
            )
            if found is None:
                continue
            source = found
        if source != target or f.path != paths[f.id]:
            moves.append((f, source, waiting, target))
    old = {source.parent for _, source, _, _ in moves}
    done: list[tuple[Path, Path]] = []
    try:
        # through waiting names, so that two tracks can swap theirs
        for _, source, waiting, _ in moves:
            if source != waiting:
                waiting.parent.mkdir(parents=True, exist_ok=True)
                source.rename(waiting)
                done.append((source, waiting))
        for f, _, waiting, target in moves:
            waiting.rename(target)
            done.append((waiting, target))
            _set_path(db, f, paths[f.id])
        db.commit()
    except BaseException:
        db.rollback()
        for before, after in reversed(done):
            before.parent.mkdir(parents=True, exist_ok=True)
            after.rename(before)
        raise
    folder = names.inside(root, next(iter(paths.values()))).parent
    _write_sidecars(db, settings, work, rows, folder)
    for parent in old - {folder}:
        _tidy(root, parent)
    return bool(moves)


# ---------------------------------------------------------------- metadata.json


def _describe(
    db: Session, work: Work, rows: list[tuple[ItemFile, Item, Edition]], cover: Media | None
) -> dict[str, Any]:
    def person(role: str) -> list[str]:
        ids = [c.creator_id for c in work.contributors if c.role == role]
        return [c.name for i in ids if (c := db.get(Creator, i)) is not None]

    series = db.get(Series, work.series_id) if work.series_id else None
    editions: dict[uuid.UUID, dict[str, Any]] = {}
    for f, item, edition in rows:
        if f.deleted_at or item.deleted_at or edition.deleted_at:
            continue
        entry = editions.setdefault(
            edition.id,
            {
                "format": edition.format,
                "title": edition.title,
                "subtitle": edition.subtitle,
                "isbn13": edition.isbn13,
                "publisher": edition.publisher,
                "published_year": edition.published_year,
                "language": edition.language,
                "page_count": edition.page_count,
                "duration_seconds": edition.duration_seconds,
                "contributors": [
                    {"role": c.role, "name": who.name}
                    for c in edition.contributors
                    if (who := db.get(Creator, c.creator_id)) is not None
                ],
                "files": [],
            },
        )
        entry["files"].append(
            {
                "name": PurePosixPath(f.path).name,
                "format": f.format,
                "size_bytes": f.size_bytes,
                "sha256": f.sha256,
                "title": f.title,
                "duration_seconds": f.duration_seconds,
                "chapters": f.chapters,
            }
        )
    return {
        "app": APP,
        "format_version": 1,
        "app_version": get_version(),
        "work": {
            "id": str(work.id),
            "title": work.title,
            "subtitle": work.subtitle,
            "original_title": work.original_title,
            "original_language": work.original_language,
            "first_published_year": work.first_published_year,
            "authors": person("author"),
            "series": {"name": series.name, "position": work.series_position} if series else None,
            "genres": sorted(g.genre for g in work.genres),
            "subjects": sorted(s.name for s in work.subjects),
            "description": work.description,
        },
        "editions": list(editions.values()),
        "cover_sha256": cover.sha256 if cover else None,
    }


def _write_sidecars(
    db: Session,
    settings: Settings,
    work: Work,
    rows: list[tuple[ItemFile, Item, Edition]],
    folder: Path,
) -> None:
    if not folder.is_dir():
        return
    target = folder / METADATA
    known = _ours(folder)
    if target.exists() and not known:
        return  # somebody else's metadata
    cover_id = next((e.cover_id for _, _, e in rows if e.cover_id), None)
    cover = db.get(Media, cover_id) if cover_id else None
    data = _describe(db, work, rows, cover)
    if known:
        before = json.loads(target.read_text(encoding="utf-8"))
        had_cover = before.get("cover_sha256")
        if {**before, "app_version": None} == {**data, "app_version": None}:
            return
    else:
        had_cover = None
    image = folder / COVER
    if (
        cover
        and (cover.sha256 != had_cover or not image.exists())
        and (known or not image.exists())
    ):
        source = media_store.media_path(settings, cover, "full")
        if source.is_file():
            part = folder / f".{COVER}.part"
            with Image.open(source) as img:
                img.convert("RGB").save(part, "JPEG", quality=90)
            part.replace(image)
    part = folder / f".{METADATA}.part"
    part.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    part.replace(target)


# ---------------------------------------------------------------- reading and removing


def open_file(
    ctx: Ctx, settings: Settings, library_id: uuid.UUID, file_id: uuid.UUID
) -> tuple[ItemFile, Path]:
    file: ItemFile = entities.load(ctx, FILE, library_id, file_id)
    path = stored_path(settings, file)
    if not path.is_file():
        raise NotFound("file missing", code="file_missing")
    return file, path


def purge(ctx: Ctx, settings: Settings, library_id: uuid.UUID, file_id: uuid.UUID) -> None:
    """Delete a file in the trash for good, on disk too. Cannot be undone."""
    ctx.require(library_id, Role.manager)
    file: ItemFile = entities.load(ctx, FILE, library_id, file_id, include_deleted=True)
    if file.deleted_at is None:
        raise Conflict("only files in the trash can be deleted for good", code="not_in_trash")
    root = library_root(settings)
    if file.path:
        path = stored_path(settings, file)
        after_commit(ctx.db, lambda: _remove(root, path))
    log.info(
        "file deleted for good", extra={"file": str(file.id), "user_id": str(ctx.actor.user_id)}
    )
    ctx.db.delete(file)
    ctx.db.flush()


def natural_key(value: str) -> list[Any]:
    """ "Kapitola 2" before "Kapitola 10"."""
    return [
        (0, int(p), "") if p.isdigit() else (1, 0, p)
        for p in re.split(r"(\d+)", value.casefold())
        if p
    ]
