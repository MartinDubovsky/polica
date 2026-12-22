"""The way of a file into the library: upload or drop-in, reading, matching, taking in.

Every import is one book (an ebook, or all files of one audiobook) and goes through

    uploading → pending → processing → done
                                     → review      "to check": the match is not certain
                                     → duplicate   the same file is already here
                                     → failed      damaged, protected (DRM), unsupported

A certain match is taken in at once: the file joins a book with the same ISBN, or the
same title and author, or becomes a new book when its own metadata are good. Anything
else waits for a person. Taking in is one undoable operation.
"""

import hashlib
import logging
import shutil
import uuid
from collections.abc import Callable
from datetime import timedelta
from difflib import SequenceMatcher
from pathlib import Path
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import delete as sql_delete
from sqlalchemy import select
from sqlalchemy.orm import Session

from polica import genres
from polica import isbn as isbnlib
from polica import media as media_store
from polica.config import Settings
from polica.db import Database, utcnow, uuid7
from polica.files import epub
from polica.files.probe import AUDIO, SUFFIXES, FileProblem, Probe, clean, probe
from polica.metadata.model import BookMetadata
from polica.models import (
    Creator,
    Edition,
    EditionWork,
    FileImport,
    Item,
    ItemFile,
    User,
    Work,
    WorkContributor,
    WorkList,
)
from polica.services import books, catalog, entities, files, organize
from polica.services.catalog import Lang, Str300, Str500, Year
from polica.services.context import Actor, Ctx, Role
from polica.services.errors import Conflict, InvalidInput, NotFound, ServiceError, Unavailable
from polica.text import fold

log = logging.getLogger(__name__)

MAX_FILES = 500
MAX_CHUNK = 32 * 1024 * 1024
MAX_OPEN = 500  # imports waiting in one library
RESERVE = 200 * 1024 * 1024  # disk space that must stay free
KEEP_DONE = timedelta(days=14)
KEEP_UPLOADING = timedelta(days=2)
WAITING = ("review", "duplicate", "failed")

Lookup = Callable[[str], BookMetadata | None]
ImageFetcher = Callable[[str], bytes | None]


class NewFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    size: Annotated[int, Field(ge=1)]


class Choice(BaseModel):
    """What a person decided about a waiting import; unset fields keep what was found."""

    model_config = ConfigDict(extra="forbid")

    work_id: uuid.UUID | None = None  # add to this book; none = a new book
    title: Str500 | None = None
    subtitle: Str500 | None = None
    authors: Annotated[list[Str300], Field(max_length=20)] | None = None
    translators: Annotated[list[Str300], Field(max_length=20)] | None = None
    narrators: Annotated[list[Str300], Field(max_length=20)] | None = None
    publisher: Str300 | None = None
    year: Year | None = None
    language: Lang | None = None
    isbn: str | None = None
    series: Str300 | None = None
    series_position: Annotated[float, Field(ge=0, le=100000)] | None = None


# ---------------------------------------------------------------- the waiting room


def staging_dir(settings: Settings, import_id: uuid.UUID) -> Path:
    return settings.library_dir / files.INCOMING / str(import_id)


def _remove_staging(settings: Settings, import_id: uuid.UUID) -> None:
    shutil.rmtree(staging_dir(settings, import_id), ignore_errors=True)


def load(ctx: Ctx, library_id: uuid.UUID, import_id: uuid.UUID) -> FileImport:
    ctx.require(library_id, Role.editor)
    row = ctx.db.get(FileImport, import_id)
    if row is None or row.library_id != library_id:
        raise NotFound("import not found")
    return row


def list_imports(ctx: Ctx, library_id: uuid.UUID, *, limit: int = 200) -> list[FileImport]:
    """Waiting ones first (they need a decision), then the newest."""
    ctx.require(library_id, Role.editor)
    rows = list(
        ctx.db.scalars(
            select(FileImport)
            .where(FileImport.library_id == library_id)
            .order_by(FileImport.id.desc())
            .limit(2000)
        )
    )
    rows.sort(key=lambda r: r.status not in WAITING)
    return rows[:limit]


def waiting_count(ctx: Ctx, library_id: uuid.UUID) -> int:
    ctx.require(library_id, Role.editor)
    stmt = select(FileImport.id).where(
        FileImport.library_id == library_id, FileImport.status.in_(WAITING)
    )
    return len(list(ctx.db.scalars(stmt)))


def check_space(settings: Settings, size: int) -> None:
    if shutil.disk_usage(files.library_root(settings)).free < size + RESERVE:
        raise Unavailable("not enough disk space", code="no_space")


def _entry(index: int, name: str, size: int) -> dict[str, Any]:
    suffix = Path(name).suffix.lower()
    if suffix not in SUFFIXES:
        raise InvalidInput("unsupported format", code="unsupported_format", field="files")
    return {
        "name": (clean(Path(name.replace("\\", "/")).name, 300) or f"{index}{suffix}"),
        "stored": f"{index}{suffix}",
        "size": size,
    }


def start(
    ctx: Ctx,
    settings: Settings,
    library_id: uuid.UUID,
    new: list[NewFile],
    *,
    work_id: uuid.UUID | None = None,
) -> FileImport:
    """Announce an upload; the contents follow in chunks."""
    ctx.require(library_id, Role.editor)
    if not new or len(new) > MAX_FILES:
        raise InvalidInput("invalid number of files", field="files")
    total = sum(f.size for f in new)
    if total > settings.file_max_mb * 1024 * 1024:
        raise InvalidInput(
            "the file is too large", code="file_too_large", max_mb=settings.file_max_mb
        )
    entries = [_entry(i, f.name, f.size) for i, f in enumerate(new)]
    if len(entries) > 1 and any(SUFFIXES[Path(e["stored"]).suffix] not in AUDIO for e in entries):
        raise InvalidInput("only an audiobook has several files", field="files")
    if work_id is not None:
        entities.load(ctx, catalog.WORK, library_id, work_id)
    open_ones = select(FileImport.id).where(
        FileImport.library_id == library_id, FileImport.status != "done"
    )
    if len(list(ctx.db.scalars(open_ones))) >= MAX_OPEN:
        raise Conflict("too many files are waiting", code="too_many_imports")
    check_space(settings, total)
    row = FileImport(
        id=uuid7(),
        library_id=library_id,
        source="upload",
        status="uploading",
        created_by=ctx.actor.user_id,
        work_id=work_id,
        label=entries[0]["name"] if len(entries) == 1 else "",
        files=entries,
    )
    ctx.db.add(row)
    ctx.db.flush()
    folder = staging_dir(settings, row.id)
    folder.mkdir(parents=True, exist_ok=True)
    files.after_rollback(ctx.db, lambda: _remove_staging(settings, row.id))
    return row


def upload_target(
    ctx: Ctx, settings: Settings, library_id: uuid.UUID, import_id: uuid.UUID, index: int
) -> tuple[Path, int]:
    """The staged file to write a chunk to, and its final size."""
    row = load(ctx, library_id, import_id)
    if row.status != "uploading" or row.source != "upload":
        raise Conflict("the upload is finished", code="upload_finished")
    if not 0 <= index < len(row.files):
        raise NotFound("no such file")
    entry = row.files[index]
    return staging_dir(settings, row.id) / entry["stored"], int(entry["size"])


def received(path: Path) -> int:
    return path.stat().st_size if path.exists() else 0


def finish(ctx: Ctx, settings: Settings, library_id: uuid.UUID, import_id: uuid.UUID) -> FileImport:
    row = load(ctx, library_id, import_id)
    if row.status != "uploading":
        return row
    folder = staging_dir(settings, row.id)
    for index, entry in enumerate(row.files):
        got = received(folder / entry["stored"])
        if got != entry["size"]:
            raise Conflict("the upload is not complete", code="upload_incomplete", index=index)
    row.status = "pending"
    ctx.db.flush()
    return row


def discard(ctx: Ctx, settings: Settings, library_id: uuid.UUID, import_id: uuid.UUID) -> None:
    """Forget an import; its waiting files are deleted. A finished one only leaves the list."""
    row = load(ctx, library_id, import_id)
    if row.status == "processing":
        raise Conflict("the file is being processed", code="busy")
    ctx.db.delete(row)
    files.after_commit(ctx.db, lambda: _remove_staging(settings, import_id))


def retry(ctx: Ctx, library_id: uuid.UUID, import_id: uuid.UUID) -> FileImport:
    """Read a waiting import again (e.g. when a catalogue did not answer)."""
    row = load(ctx, library_id, import_id)
    if row.status not in WAITING:
        raise Conflict("the file is not waiting", code="not_waiting")
    row.status, row.reason, row.candidates = "pending", None, []
    ctx.db.flush()
    return row


# ---------------------------------------------------------------- reading what came


def _similar(a: str | None, b: str | None) -> bool:
    """Titles of the same book? Subtitles and small spelling differences are ignored."""
    x, y = (fold("".join(c if c.isalnum() else " " for c in v or "")) for v in (a, b))
    if not x or not y:
        return False
    short, long = sorted((x, y), key=len)
    if long.startswith(short + " ") or x == y:
        return True
    return SequenceMatcher(None, x, y).ratio() >= 0.8


def _guess_from_name(name: str) -> tuple[str | None, list[str]]:
    """ "Author - Title.epub" is common, but the order is not certain: only the words."""
    text = clean(Path(name).stem.replace("_", " ")) or ""
    parts = [p.strip() for p in text.split(" - ") if p.strip()]
    if len(parts) == 2:
        return parts[1], [parts[0]]
    return text or None, []


def _most_common(values: list[str | None]) -> str | None:
    present = [v for v in values if v]
    return max(present, key=present.count) if present else None


def _combine(probes: list[Probe]) -> Probe:
    """One audiobook out of its tracks."""
    first = probes[0]
    if len(probes) == 1:
        return first
    first.title = _most_common([p.title for p in probes if p.strong]) or first.title
    first.duration = sum(p.duration or 0 for p in probes) or None
    first.cover = next((p.cover for p in probes if p.cover), None)
    first.strong = sum(p.strong for p in probes) * 2 > len(probes)
    first.description = next((p.description for p in probes if p.description), None)
    return first


SIDECAR_FIELDS = (
    "title", "subtitle", "authors", "translators", "publisher", "year", "language",
    "description", "subjects", "series", "series_position", "isbn",
)  # fmt: skip


class Analysis(BaseModel):
    files: list[dict[str, Any]]
    found: dict[str, Any]
    verified: bool = False
    """A catalogue knows the ISBN and calls the book the same."""
    strong: bool = False


def analyse(
    folder: Path,
    entries: list[dict[str, Any]],
    before: dict[str, Any],
    label: str,
    lookup: Lookup,
    fetch_image: ImageFetcher,
) -> Analysis:
    """Read the staged files and ask the catalogues. No database access: this may take
    long. Raises :class:`FileProblem`."""
    read: list[tuple[dict[str, Any], Probe]] = []
    for entry in entries:
        path = folder / entry["stored"]
        info = probe(path)
        info_cover, info.cover = info.cover, None
        kept = {
            **entry,
            "sha256": entry.get("sha256") or _sha256(path),
            "size": path.stat().st_size,
            "format": info.format,
            "title": info.track_title if info.format in AUDIO else None,
            "page_count": info.page_count,
            "duration": info.duration,
            "chapters": info.chapters,
        }
        info.cover = info_cover if not any(p.cover for _, p in read) else None
        read.append((kept, info))
    if len(read) > 1:
        if any(p.format not in AUDIO for _, p in read):
            raise FileProblem("mixed_files")
        numbered = [(p.disc or 1, p.track) for _, p in read]
        if all(t for _, t in numbered) and len(set(numbered)) == len(numbered):
            read.sort(key=lambda r: (r[1].disc or 1, r[1].track or 0))
        else:
            read.sort(key=lambda r: files.natural_key(r[0]["name"]))
    info = _combine([p for _, p in read])

    sidecar = folder / str(before.get("sidecar") or "")
    if before.get("sidecar") and sidecar.is_file() and (opf := epub.read_opf(sidecar)):
        # Calibre's own record is what the user curated: it wins over the file
        for key in SIDECAR_FIELDS:
            if value := getattr(opf, key):
                setattr(info, key, value)
        info.strong = info.strong or opf.strong

    guessed_title, guessed_authors = _guess_from_name(label or entries[0]["name"])
    book: BookMetadata | None = None
    isbn, verified = info.isbn or info.text_isbn, False
    if isbn:
        try:
            book = lookup(isbn)
        except ServiceError:
            book = None
        if book is not None and book.title:
            known = info.title or guessed_title
            verified = _similar(known, book.title) or _similar(
                " ".join([*guessed_authors, guessed_title or ""]), book.title
            )
            if not verified and info.title:
                book = None  # the number belongs to another book
                isbn = info.isbn
    found: dict[str, Any] = {
        "title": info.title or (book.title if book else None) or guessed_title,
        "subtitle": info.subtitle,
        "authors": info.authors or (book.authors if book else []) or guessed_authors,
        "translators": info.translators,
        "narrators": info.narrators,
        "publisher": info.publisher or (book.publisher if book else None),
        "year": info.year,
        "language": info.language or (book.language if book else None),
        "description": info.description,
        "subjects": info.subjects,
        "series": info.series,
        "series_position": info.series_position,
        "isbn": isbn,
        "page_count": info.page_count or (book.page_count if book else None),
        "duration": info.duration,
        "links": [],
        "source": book.source if book else None,
        "cover": False,
    }
    if info.format in AUDIO:
        found["page_count"] = None
    if book is not None:
        found["subtitle"] = found["subtitle"] or book.subtitle
        found["year"] = found["year"] or book.published_year
        found["description"] = found["description"] or book.description
        found["subjects"] = found["subjects"] or book.subjects[:30]
        found["links"] = book.links[:10]
    found["genres"], found["subjects"] = genres.sort_out(found["subjects"])
    if not found["genres"] and book is not None:
        found["genres"] = book.genres
    found["cover"] = _store_cover(folder, before, info.cover, book, fetch_image)
    return Analysis(
        files=[entry for entry, _ in read], found=found, verified=verified, strong=info.strong
    )


def _sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def cover_path(settings: Settings, import_id: uuid.UUID) -> Path:
    return staging_dir(settings, import_id) / "cover.img"


def _store_cover(
    folder: Path,
    before: dict[str, Any],
    embedded: bytes | None,
    book: BookMetadata | None,
    fetch_image: ImageFetcher,
) -> bool:
    """Keep the best readable cover next to the staged files."""
    candidates: list[Callable[[], bytes | None]] = []
    if before.get("sidecar_cover"):
        candidates.append(lambda: (folder / str(before["sidecar_cover"])).read_bytes())
    candidates.append(lambda: embedded)
    for url in book.cover_urls[:3] if book else []:
        candidates.append(lambda url=url: fetch_image(url))  # type: ignore[misc]
    for candidate in candidates:
        try:
            data = candidate()
            if data:
                media_store.thumbnail_webp(data, 200)  # readable?
                (folder / "cover.img").write_bytes(data)
                return True
        except ServiceError, OSError:
            continue
    return False


# ---------------------------------------------------------------- matching


class Match(BaseModel):
    work_id: uuid.UUID | None = None
    candidates: list[uuid.UUID] = Field(default_factory=list)
    reason: str | None = None  # why a person has to look


def match(ctx: Ctx, row: FileImport, a: Analysis) -> Match:
    """Which book is it? ``reason`` is set when it is not certain."""
    if row.work_id is not None:
        return Match(work_id=row.work_id)
    found = a.found
    title, authors = found.get("title") or "", found.get("authors") or []
    by_isbn: list[uuid.UUID] = []
    if found.get("isbn"):
        by_isbn = [h.work.id for h in catalog.find_by_isbn(ctx, row.library_id, found["isbn"])]
    if len(by_isbn) == 1:
        return Match(work_id=by_isbn[0], candidates=by_isbn)
    same = (
        [
            w.id
            for w in catalog.possible_duplicates(ctx, row.library_id, title=title, authors=authors)
        ]
        if title
        else []
    )
    candidates = list(dict.fromkeys([*by_isbn, *same]))
    if len(candidates) > 1:
        return Match(candidates=candidates, reason="several_matches")
    if len(candidates) == 1:
        # without an author on both sides the same title may be another book
        work = ctx.db.get(Work, candidates[0])
        if authors and work is not None and work.contributors:
            return Match(work_id=candidates[0], candidates=candidates)
        return Match(work_id=candidates[0], candidates=candidates, reason="uncertain_match")
    close = _close_works(ctx, row.library_id, title, authors)
    if close:
        return Match(candidates=close, reason="similar_exists")
    if a.strong or a.verified:
        return Match()
    return Match(reason="uncertain_metadata")


def _close_works(
    ctx: Ctx, library_id: uuid.UUID, title: str, authors: list[str]
) -> list[uuid.UUID]:
    """Books of the same authors with a similar title."""
    keys = {fold(a) for a in authors}
    if not keys or not title:
        return []
    stmt = (
        select(Work)
        .join(WorkContributor, WorkContributor.work_id == Work.id)
        .join(Creator, Creator.id == WorkContributor.creator_id)
        .where(Work.library_id == library_id, Work.deleted_at.is_(None), Creator.name_key.in_(keys))
        .distinct()
    )
    return [w.id for w in ctx.db.scalars(stmt) if _similar(w.title, title)][:10]


# ---------------------------------------------------------------- taking in


def _missing(obj: Any, values: dict[str, Any]) -> dict[str, Any]:
    """Values for fields that are still empty; what is filled in stays."""
    return {k: v for k, v in values.items() if v and not getattr(obj, k)}


def _edition_for(
    ctx: Ctx, work: Work, fmt: str, isbn: str | None, language: str | None
) -> Edition | None:
    """An edition of the work this file belongs to, if there is one."""
    editions = list(
        ctx.db.scalars(
            select(Edition)
            .join(EditionWork, EditionWork.edition_id == Edition.id)
            .where(
                EditionWork.work_id == work.id,
                Edition.format == fmt,
                Edition.deleted_at.is_(None),
            )
            .order_by(Edition.created_at)
        )
    )
    if isbn:
        for e in editions:
            if e.isbn13 == isbn:
                return e
    fitting = [
        e
        for e in editions
        if not (isbn and e.isbn13) and not (language and e.language and e.language != language)
    ]
    return fitting[0] if len(fitting) == 1 else None


def _isbn_of_print(ctx: Ctx, work: Work, fmt: str, isbn: str | None) -> bool:
    if not isbn:
        return False
    stmt = (
        select(Edition.id)
        .join(EditionWork, EditionWork.edition_id == Edition.id)
        .where(
            EditionWork.work_id == work.id,
            Edition.isbn13 == isbn,
            Edition.format != fmt,
            Edition.deleted_at.is_(None),
        )
        .limit(1)
    )
    return ctx.db.scalar(stmt) is not None


def _item_for(ctx: Ctx, edition: Edition, formats: set[str]) -> Item | None:
    """A digital copy that does not have this format yet (EPUB and PDF go together)."""
    for item in ctx.db.scalars(
        select(Item)
        .where(Item.edition_id == edition.id, Item.kind == "digital", Item.deleted_at.is_(None))
        .order_by(Item.created_at)
    ):
        have = set(
            ctx.db.scalars(
                select(ItemFile.format).where(
                    ItemFile.item_id == item.id, ItemFile.deleted_at.is_(None)
                )
            )
        )
        if not have or not (have & formats or (have | formats) & set(AUDIO)):
            return item
    return None


def _creators(ctx: Ctx, library_id: uuid.UUID, found: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for role, key in (("translator", "translators"), ("narrator", "narrators")):
        for name in found.get(key) or []:
            out.append({"creator_id": books._creator_id(ctx, library_id, name), "role": role})
    return out


def take_in(ctx: Ctx, settings: Settings, row: FileImport, choice: Choice) -> FileImport:
    """Create (or complete) the book and move the files to their place."""
    library_id = row.library_id
    ctx.require(library_id, Role.editor)
    folder = staging_dir(settings, row.id)
    if not row.files or any(not (folder / e["stored"]).is_file() for e in row.files):
        raise Conflict("the waiting files are gone", code="file_missing")
    found = dict(row.found)
    found.update(choice.model_dump(exclude_unset=True, exclude={"work_id"}))
    if choice.isbn:
        norm = isbnlib.normalize(choice.isbn)
        if norm is None:
            raise InvalidInput("invalid ISBN", field="isbn", code="invalid_isbn")
        found["isbn"] = norm[0]
    if not found.get("title") and choice.work_id is None:
        raise InvalidInput("a title is needed", field="title")

    formats = {e["format"] for e in row.files}
    fmt = "audiobook" if formats & set(AUDIO) else "ebook"
    duration = sum(e.get("duration") or 0 for e in row.files)
    details = {
        "publisher": found.get("publisher"),
        "published_year": found.get("year"),
        "language": found.get("language"),
        "page_count": found.get("page_count") if fmt == "ebook" else None,
        "duration_seconds": max(1, round(duration)) if duration else None,
        "description": None,
    }
    cover_id = None
    cover = cover_path(settings, row.id)
    if cover.is_file():
        try:
            cover_id = media_store.store_image(
                ctx.db, settings, library_id=library_id, kind="cover", data=cover.read_bytes()
            ).id
        except InvalidInput:
            cover_id = None

    if choice.work_id is None:
        added = books.add_book(
            ctx,
            library_id,
            books.AddBook(
                work=books.NewWork(
                    title=found["title"],
                    subtitle=found.get("subtitle"),
                    authors=found.get("authors") or [],
                    description=found.get("description"),
                    genres=found.get("genres") or [],
                    subjects=found.get("subjects") or [],
                    series_name=found.get("series"),
                    series_position=found.get("series_position"),
                    external_links=found.get("links") or [],
                ),
                edition=_edition_data(ctx, library_id, fmt, found, details),
                cover_id=cover_id,
                item={"kind": "digital", "ownership": "owned"},
            ),
        )
        work: Work = entities.load(ctx, catalog.WORK, library_id, added.work_id)
        assert added.item_id is not None
        item_id = added.item_id
    else:
        work = entities.load(ctx, catalog.WORK, library_id, choice.work_id)
        edition = _edition_for(ctx, work, fmt, found.get("isbn"), found.get("language"))
        if edition is None:
            if _isbn_of_print(ctx, work, fmt, found.get("isbn")):
                found["isbn"] = None  # an ebook often prints the number of the paper book
            data = _edition_data(ctx, library_id, fmt, found, details)
            data["work_ids"] = [work.id]
            if cover_id:
                data["cover_id"] = cover_id
            if found.get("title") and fold(found["title"]) != work.title_key:
                data["title"] = found["title"]
            edition = entities.create(ctx, catalog.EDITION, library_id, data)
        else:
            more = _missing(edition, {**details, "cover_id": cover_id, "isbn13": found.get("isbn")})
            if not edition.contributors and (people := _creators(ctx, library_id, found)):
                more["contributors"] = people
            if more:
                entities.update(
                    ctx, catalog.EDITION, library_id, edition.id, more, expected_version=None
                )
        item = _item_for(ctx, edition, formats) or entities.create(
            ctx,
            catalog.ITEM,
            library_id,
            {"edition_id": edition.id, "kind": "digital", "ownership": "owned"},
        )
        item_id = item.id
        if found.get("description") and not work.description:
            entities.update(
                ctx,
                catalog.WORK,
                library_id,
                work.id,
                {"description": found["description"]},
                expected_version=None,
            )

    staged: dict[uuid.UUID, Path] = {}
    for position, e in enumerate(row.files):
        file = entities.create(
            ctx,
            files.FILE,
            library_id,
            {
                "item_id": item_id,
                "format": e["format"],
                "size_bytes": e["size"],
                "sha256": e["sha256"],
                "original_name": e["name"],
                "title": e.get("title"),
                "position": position,
                "page_count": e.get("page_count"),
                "duration_seconds": e.get("duration"),
                "chapters": e.get("chapters") or [],
            },
        )
        staged[file.id] = folder / e["stored"]
    files.place(ctx, settings, work, staged)
    _add_to_list(ctx, library_id, work.id)
    row.status, row.reason = "done", None
    row.result_work_id, row.group_id = work.id, ctx.group_id
    ctx.db.flush()
    files.after_commit(ctx.db, lambda: _remove_staging(settings, row.id))
    return row


def _edition_data(
    ctx: Ctx, library_id: uuid.UUID, fmt: str, found: dict[str, Any], details: dict[str, Any]
) -> dict[str, Any]:
    data = {"format": fmt, **{k: v for k, v in details.items() if v}}
    if found.get("isbn"):
        data["isbn13"] = found["isbn"]
    if found.get("source"):
        data["metadata_source"] = found["source"]
    if people := _creators(ctx, library_id, found):
        data["contributors"] = people
    return data


def _add_to_list(ctx: Ctx, library_id: uuid.UUID, work_id: uuid.UUID) -> None:
    list_id = files.settings_of(ctx.db, library_id).list_id
    target = ctx.db.get(WorkList, list_id) if list_id else None
    if target is None or target.deleted_at is not None or target.owner_user_id is not None:
        return
    organize.change_list_works(ctx, library_id, target.id, add=[work_id])


def accept(
    ctx: Ctx, settings: Settings, library_id: uuid.UUID, import_id: uuid.UUID, choice: Choice
) -> FileImport:
    """A person decided about a waiting import."""
    row = load(ctx, library_id, import_id)
    if row.status not in ("review", "duplicate"):
        raise Conflict("the file is not waiting", code="not_waiting")
    return take_in(ctx, settings, row, choice)


# ---------------------------------------------------------------- the worker


def _actor(db: Session, row: FileImport) -> Actor:
    """Uploads act for the person who sent them (with their current role); files from
    the drop-in folder for the app itself."""
    if row.source == "dropin":
        return Actor(user_id=None, source="import", system=True)
    user = db.get(User, row.created_by) if row.created_by else None
    return Actor(user_id=user.id if user else None, source="import")


def process(
    settings: Settings,
    database: Database,
    import_id: uuid.UUID,
    lookup: Lookup,
    fetch_image: ImageFetcher,
) -> str:
    """Read one pending import and take it in, or say why it has to wait."""
    with database.session_factory() as db:
        row = db.get(FileImport, import_id)
        if row is None or row.status != "pending":
            return row.status if row else "gone"
        row.status = "processing"
        entries, before, label = list(row.files), dict(row.found), row.label
        db.commit()
    folder = staging_dir(settings, import_id)
    try:
        a = analyse(folder, entries, before, label, lookup, fetch_image)
        problem = None
    except FileProblem as e:
        a, problem = None, e.code
    except OSError:
        log.exception("a waiting file could not be read")
        a, problem = None, "file_missing"
    except Exception:
        log.exception("a file could not be processed")
        a, problem = None, "damaged"

    with database.session_factory() as db:
        row = db.get(FileImport, import_id)
        if row is None:  # discarded meanwhile
            _remove_staging(settings, import_id)
            return "gone"
        if a is None:
            row.status, row.reason = "failed", problem
            db.commit()
            return row.status
        row.files, row.found = a.files, {**before, **a.found}
        db.commit()
        try:
            _decide(Ctx(db=db, actor=_actor(db, row)), settings, row, a)
            db.commit()
        except Exception as e:
            db.rollback()
            row = db.get(FileImport, import_id, populate_existing=True)
            if row is None:
                return "gone"
            if isinstance(e, ServiceError):
                log.warning("a file waits for a decision", extra={"reason": e.code})
                reason = e.code if e.code in KNOWN_REASONS else "uncertain_metadata"
            else:
                log.exception("a file could not be taken in")
                reason = "internal_error"
            row.status, row.reason = "review", reason
            db.commit()
        return row.status


KNOWN_REASONS = {"library_dir_unavailable", "no_space", "file_missing", "forbidden"}


def _decide(ctx: Ctx, settings: Settings, row: FileImport, a: Analysis) -> None:
    hashes = {e["sha256"] for e in a.files}
    known = ctx.db.scalar(
        select(EditionWork.work_id)
        .join(Item, Item.edition_id == EditionWork.edition_id)
        .join(ItemFile, ItemFile.item_id == Item.id)
        .where(
            ItemFile.library_id == row.library_id,
            ItemFile.sha256.in_(hashes),
            ItemFile.deleted_at.is_(None),
            Item.deleted_at.is_(None),
        )
        .limit(1)
    )
    if known is not None:
        row.status, row.reason = "duplicate", "same_file"
        row.candidates = [str(known)]
        return
    m = match(ctx, row, a)
    reason = m.reason
    if reason is None and row.work_id is None:
        if not files.settings_of(ctx.db, row.library_id).auto_add:
            reason = "auto_off"
        elif m.work_id is not None and _has_format(ctx, m.work_id, a):
            reason = "same_format_exists"
    if reason is None:
        take_in(ctx, settings, row, Choice(work_id=m.work_id))
        return
    row.status, row.reason = "review", reason
    row.candidates = [str(w) for w in m.candidates]


def _has_format(ctx: Ctx, work_id: uuid.UUID, a: Analysis) -> bool:
    """The book already has another file of this kind: a better copy, or a duplicate?"""
    formats = {e["format"] for e in a.files}
    wanted = set(AUDIO) if formats & set(AUDIO) else formats
    stmt = (
        select(ItemFile.id)
        .join(Item, Item.id == ItemFile.item_id)
        .join(EditionWork, EditionWork.edition_id == Item.edition_id)
        .where(
            EditionWork.work_id == work_id,
            ItemFile.format.in_(wanted),
            ItemFile.deleted_at.is_(None),
            Item.deleted_at.is_(None),
        )
        .limit(1)
    )
    return ctx.db.scalar(stmt) is not None


def pending(database: Database) -> list[uuid.UUID]:
    with database.session_factory() as db:
        return list(
            db.scalars(
                select(FileImport.id).where(FileImport.status == "pending").order_by(FileImport.id)
            )
        )


def recover(settings: Settings, database: Database) -> None:
    """After a restart: what was being processed starts again."""
    with database.session_factory() as db:
        for row in db.scalars(select(FileImport).where(FileImport.status == "processing")):
            row.status = "pending"
        for row in db.scalars(
            select(FileImport).where(
                FileImport.status == "uploading", FileImport.source == "dropin"
            )
        ):
            # moving from the drop-in folder was interrupted: go on with what is here
            folder = staging_dir(settings, row.id)
            row.files = [e for e in row.files if received(folder / e["stored"]) == e["size"]]
            if row.files:
                row.status = "pending"
            else:
                db.delete(row)
        db.commit()


def clean_up(settings: Settings, database: Database) -> None:
    """Forget finished imports and abandoned uploads, and folders nobody knows."""
    now = utcnow()
    with database.session_factory() as db:
        db.execute(
            sql_delete(FileImport).where(
                FileImport.status == "done", FileImport.updated_at < now - KEEP_DONE
            )
        )
        db.execute(
            sql_delete(FileImport).where(
                FileImport.status == "uploading", FileImport.updated_at < now - KEEP_UPLOADING
            )
        )
        db.commit()
        known = {str(i) for i in db.scalars(select(FileImport.id))}
    root = settings.library_dir / files.INCOMING
    if root.is_dir():
        for folder in root.iterdir():
            # a folder may be a moment older than its record
            fresh = now.timestamp() - folder.lstat().st_mtime < 3600
            if folder.name not in known and not fresh and folder.is_dir():
                shutil.rmtree(folder, ignore_errors=True)
