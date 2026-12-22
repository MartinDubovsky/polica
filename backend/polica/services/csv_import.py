"""Generic CSV import of books: preview, column mapping, dry run, import.

The file is any table with a header row (a spreadsheet saved as CSV, an export
of another catalogue app). The user maps its columns to book fields; every row
then goes through :func:`polica.services.books.add_book`, so creators and series
are matched by name, values are validated like in the add form, and the whole
import is one history group that can be undone.

Nothing here knows any particular source: header names are only used to suggest
a mapping, which the user confirms.
"""

import csv
import io
import re
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import date
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select

from polica import genres
from polica import isbn as isbnlib
from polica.models import Bookcase, Creator, Edition, Room, Shelf, Work, WorkContributor
from polica.services import books
from polica.services.context import Ctx, Role
from polica.services.errors import InvalidInput
from polica.text import fold

MAX_BYTES = 20 * 1024**2
MAX_ROWS = 20_000
MAX_COLUMNS = 200
MAX_CELL = 10_000
PREVIEW_ROWS = 8
MAX_ERRORS = 100

Target = Literal[
    "title",
    "subtitle",
    "authors",
    "series",
    "series_position",
    "first_published_year",
    "original_title",
    "description",
    "subjects",
    "isbn",
    "publisher",
    "published_year",
    "language",
    "page_count",
    "format",
    "shelf",
    "acquired_on",
    "note",
]
TARGETS: tuple[str, ...] = Target.__args__  # type: ignore[attr-defined]
Encoding = Literal["auto", "utf-8", "cp1250", "cp1252"]
Delimiter = Literal["auto", ",", ";", "\t", "|"]
Format = Literal["print_book", "ebook", "audiobook", "magazine", "comic", "other_print"]
FORMATS: tuple[str, ...] = Format.__args__  # type: ignore[attr-defined]

# Header names (folded) that suggest a target. Common words in the four UI
# languages and in exports of popular catalogue apps; the user confirms.
_HINTS: dict[str, tuple[str, ...]] = {
    "title": ("title", "nazov", "titul", "titel", "titulo", "nazov knihy", "book title"),
    "subtitle": ("subtitle", "podtitul", "untertitel", "subtitulo"),
    "authors": (
        "author",
        "authors",
        "autor",
        "autori",
        "autorka",
        "autoren",
        "autores",
        "author l-f",
        "creator",
        "creators",
    ),
    "series": ("series", "seria", "serie", "reihe", "edicia"),
    "series_position": (
        "series position",
        "series number",
        "volume",
        "diel",
        "cislo v serii",
        "band",
        "numero",
        "part",
        "volumen",
    ),
    "first_published_year": (
        "original publication year",
        "first published",
        "rok prveho vydania",
        "erstveroffentlichung",
    ),
    "original_title": ("original title", "povodny nazov", "originaltitel", "titulo original"),
    "description": ("description", "popis", "anotacia", "beschreibung", "descripcion", "summary"),
    "subjects": (
        "subjects",
        "subject",
        "tags",
        "genre",
        "genres",
        "zaner",
        "zanre",
        "stitky",
        "schlagworter",
        "genero",
        "bookshelves",
    ),
    "isbn": ("isbn", "isbn13", "isbn 13", "isbn10", "isbn 10", "ean"),
    "publisher": ("publisher", "vydavatel", "vydavatelstvo", "verlag", "editorial"),
    "published_year": (
        "year",
        "year published",
        "rok",
        "rok vydania",
        "jahr",
        "erscheinungsjahr",
        "ano",
        "publication year",
    ),
    "language": ("language", "jazyk", "sprache", "idioma"),
    "page_count": (
        "pages",
        "number of pages",
        "page count",
        "strany",
        "pocet stran",
        "seiten",
        "paginas",
    ),
    "format": (
        "format",
        "formats",
        "formaty",
        "formate",
        "formatos",
        "binding",
        "vazba",
        "typ",
        "type",
        "einband",
        "formato",
    ),
    "shelf": (
        "shelf",
        "location",
        "polica",
        "umiestnenie",
        "miesto",
        "regal",
        "standort",
        "ubicacion",
    ),
    "acquired_on": (
        "date added",
        "acquired",
        "datum kupy",
        "kupene",
        "datum pridania",
        "kaufdatum",
        "fecha de compra",
    ),
    "note": ("note", "notes", "poznamka", "poznamky", "notiz", "notizen", "nota", "notas"),
}

_LANGUAGES = {
    "slovencina": "sk",
    "slovak": "sk",
    "slowakisch": "sk",
    "eslovaco": "sk",
    "cestina": "cs",
    "czech": "cs",
    "tschechisch": "cs",
    "checo": "cs",
    "anglictina": "en",
    "english": "en",
    "englisch": "en",
    "ingles": "en",
    "nemcina": "de",
    "german": "de",
    "deutsch": "de",
    "aleman": "de",
    "spanielcina": "es",
    "spanish": "es",
    "spanisch": "es",
    "espanol": "es",
    "madarcina": "hu",
    "hungarian": "hu",
    "polstina": "pl",
    "polish": "pl",
    "francuzstina": "fr",
    "french": "fr",
    "rustina": "ru",
    "russian": "ru",
    "taliancina": "it",
    "italian": "it",
}


class Options(BaseModel):
    """What the user chose in the wizard."""

    encoding: Encoding = "auto"
    delimiter: Delimiter = "auto"
    mapping: Annotated[dict[str, Target], Field(max_length=MAX_COLUMNS)] = Field(
        default_factory=dict
    )
    """Column index (as a string) → target field."""
    default_format: Format = "print_book"
    create_items: bool = True
    duplicates: Literal["skip", "import"] = "skip"


@dataclass
class Table:
    encoding: str
    delimiter: str
    columns: list[str]
    rows: list[list[str]]


@dataclass
class Preview:
    encoding: str
    delimiter: str
    columns: list[str]
    rows: list[list[str]]
    total_rows: int
    suggested: dict[str, str]


@dataclass
class RowError:
    row: int
    title: str
    code: Literal["no_title", "invalid"]
    fields: list[str]
    """The fields with invalid values, as far as known."""


@dataclass
class Result:
    created: int = 0
    duplicates: int = 0
    unplaced: int = 0
    errors: list[RowError] = field(default_factory=list)
    error_count: int = 0
    group_id: uuid.UUID | None = None


# --- reading the file ----------------------------------------------------------------


def _decode(data: bytes, encoding: str) -> tuple[str, str]:
    if len(data) > MAX_BYTES:
        raise InvalidInput("the file is too large", code="import_too_large")
    if b"\x00" in data[:4096]:
        raise InvalidInput("not a CSV file", code="csv_invalid")
    if encoding != "auto":
        return data.decode(encoding, errors="replace").removeprefix("﻿"), encoding
    try:
        return data.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        return data.decode("cp1250", errors="replace"), "cp1250"


def _sniff(text: str) -> str:
    head = text.split("\n", 5)[:5]
    best, score = ",", -1
    for d in (",", ";", "\t", "|"):
        counts = [line.count(d) for line in head if line.strip()]
        if counts and min(counts) > 0 and min(counts) > score:
            best, score = d, min(counts)
    return best


def read_table(data: bytes, encoding: str = "auto", delimiter: str = "auto") -> Table:
    text, used = _decode(data, encoding)
    delim = _sniff(text) if delimiter == "auto" else delimiter
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delim)
    try:
        header = next(reader, None)
        if not header or not any(h.strip() for h in header):
            raise InvalidInput("the file has no header row", code="csv_invalid")
        if len(header) > MAX_COLUMNS:
            raise InvalidInput("too many columns", code="csv_invalid")
        rows: list[list[str]] = []
        for row in reader:
            if not any(cell.strip() for cell in row):
                continue
            if len(rows) >= MAX_ROWS:
                raise InvalidInput("too many rows", code="import_too_large")
            rows.append([cell.strip()[:MAX_CELL] for cell in row[:MAX_COLUMNS]])
    except csv.Error as e:
        raise InvalidInput("the file is not a valid CSV", code="csv_invalid") from e
    columns = [h.strip().removeprefix("﻿")[:200] for h in header]
    return Table(encoding=used, delimiter=delim, columns=columns, rows=rows)


def suggest(columns: list[str]) -> dict[str, str]:
    taken: set[str] = set()
    out: dict[str, str] = {}
    for i, name in enumerate(columns):
        key = re.sub(r"[_\-.:#()]+", " ", fold(name)).strip()
        key = " ".join(key.split())
        for target, hints in _HINTS.items():
            if target not in taken and key in hints:
                out[str(i)] = target
                taken.add(target)
                break
    return out


def preview(ctx: Ctx, library_id: uuid.UUID, data: bytes, options: Options) -> Preview:
    ctx.require(library_id, Role.editor)
    table = read_table(data, options.encoding, options.delimiter)
    return Preview(
        encoding=table.encoding,
        delimiter=table.delimiter,
        columns=table.columns,
        rows=table.rows[:PREVIEW_ROWS],
        total_rows=len(table.rows),
        suggested=suggest(table.columns),
    )


# --- values --------------------------------------------------------------------------


def _split(value: str, separators: str = ";|&\n") -> list[str]:
    parts = re.split("[" + re.escape(separators) + "]", value)
    return list(dict.fromkeys(p.strip() for p in parts if p.strip()))


def _year(value: str) -> int | None:
    m = re.search(r"-?\d{1,4}", value)
    return int(m.group()) if m and -3000 <= int(m.group()) <= 2100 else None


def _int(value: str) -> int | None:
    m = re.search(r"\d+", value.replace(" ", "").replace(" ", ""))
    return int(m.group()) if m else None


def _float(value: str) -> float | None:
    m = re.search(r"\d+(?:[.,]\d+)?", value)
    return float(m.group().replace(",", ".")) if m else None


def _date(value: str) -> date | None:
    value = value.strip()
    for pattern, order in (
        (r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", "ymd"),
        (r"^(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})", "dmy"),
        (r"^(\d{1,2})/(\d{1,2})/(\d{4})", "dmy"),
    ):
        m = re.match(pattern, value)
        if m:
            a, b, c = (int(x) for x in m.groups())
            y, mo, d = (a, b, c) if order == "ymd" else (c, b, a)
            try:
                return date(y, mo, d)
            except ValueError:
                return None
    return None


def _isbn(value: str) -> str | None:
    for token in re.findall(r"[0-9Xx\-\s]{10,17}", value):
        norm = isbnlib.normalize(token)
        if norm:
            return norm[0]
    return None


def _language(value: str) -> str | None:
    key = fold(value)
    if re.fullmatch(r"[a-z]{2,3}", key):
        return key
    return _LANGUAGES.get(key)


def _format(value: str, default: str) -> str:
    key = fold(value)
    if "audio" in key or "mp3" in key or "horbuch" in key:
        return "audiobook"
    if any(
        w in key
        for w in (
            "ebook",
            "e-book",
            "e-kniha",
            "epub",
            "kindle",
            "mobi",
            "pdf",
            "elektron",
            "electron",
        )
    ):
        return "ebook"
    if any(w in key for w in ("magazin", "casopis", "zeitschrift", "revista", "magazine")):
        return "magazine"
    if any(w in key for w in ("komiks", "comic", "manga", "historieta")):
        return "comic"
    if key in FORMATS:
        return key
    return default


def _path_key(value: str) -> str:
    return "/".join(fold(p) for p in re.split(r"\s*[/>›|]\s*", value) if p.strip())


def _shelves(ctx: Ctx, library_id: uuid.UUID) -> dict[str, uuid.UUID | None]:
    """Shelf by name, bookcase/shelf or room/bookcase/shelf; None when ambiguous."""
    rows = ctx.db.execute(
        select(Shelf.id, Shelf.name, Bookcase.name, Room.name)
        .join(Bookcase, Bookcase.id == Shelf.bookcase_id)
        .join(Room, Room.id == Bookcase.room_id)
        .where(Shelf.library_id == library_id, Shelf.deleted_at.is_(None))
        .where(Bookcase.deleted_at.is_(None), Room.deleted_at.is_(None))
    ).all()
    out: dict[str, uuid.UUID | None] = {}
    for shelf_id, shelf, case, room in rows:
        for key in (
            fold(shelf),
            f"{fold(case)}/{fold(shelf)}",
            f"{fold(room)}/{fold(case)}/{fold(shelf)}",
        ):
            out[key] = None if key in out and out[key] != shelf_id else shelf_id
    return out


def _existing(ctx: Ctx, library_id: uuid.UUID) -> tuple[set[str], set[tuple[str, str]]]:
    isbns = set(
        ctx.db.scalars(
            select(Edition.isbn13).where(
                Edition.library_id == library_id,
                Edition.deleted_at.is_(None),
                Edition.isbn13.is_not(None),
            )
        )
    )
    works: set[tuple[str, str]] = set()
    rows = ctx.db.execute(
        select(Work.title_key, Creator.name_key)
        .outerjoin(WorkContributor, WorkContributor.work_id == Work.id)
        .outerjoin(Creator, Creator.id == WorkContributor.creator_id)
        .where(Work.library_id == library_id, Work.deleted_at.is_(None))
    ).all()
    for title, author in rows:
        works.add((title, author or ""))
    return {i for i in isbns if i}, works


def _loc(errors: Any) -> list[str]:
    """Field names from validation errors (the last named part of each location)."""
    out: list[str] = []
    for err in errors if isinstance(errors, list) else []:
        loc = err.get("loc", ()) if isinstance(err, dict) else ()
        names = [p for p in loc if isinstance(p, str)]
        if names and names[-1] not in out:
            out.append(names[-1])
    return out


def _fields(e: InvalidInput) -> list[str]:
    field = e.details.get("field")
    return _loc(e.details.get("errors")) or ([field] if isinstance(field, str) else [])


# --- import --------------------------------------------------------------------------


def _rows(table: Table, mapping: dict[str, Target]) -> Iterator[tuple[int, dict[str, str]]]:
    for n, row in enumerate(table.rows, start=2):  # row 1 is the header
        values: dict[str, str] = {}
        for col, target in mapping.items():
            i = int(col)
            if i < len(row) and row[i]:
                values[target] = (values.get(target, "") + "; " + row[i]).strip("; ")
        yield n, values


def _payload(
    values: dict[str, str], options: Options, shelves: dict[str, uuid.UUID | None]
) -> tuple[books.AddBook, bool]:
    """The add-book payload for one row, and whether a given shelf was not found."""
    work: dict[str, Any] = {"title": values["title"]}
    for key in ("subtitle", "original_title", "description"):
        if values.get(key):
            work[key] = values[key]
    if values.get("authors"):
        work["authors"] = _split(values["authors"])[:20]
    if values.get("subjects"):
        # the whole cell may be one genre ("Dom, záhrada a hobby") or a list of them
        names = [values["subjects"].strip()]
        if genres.find(names[0]) is None:
            names = _split(values["subjects"], ";|\n")
            names = [p for n in names for p in ([n] if genres.find(n) else _split(n, ","))]
        found, topics = genres.sort_out(names)
        work["genres"], work["subjects"] = found, topics[:50]
    if values.get("series"):
        work["series_name"] = values["series"]
        if values.get("series_position"):
            work["series_position"] = _float(values["series_position"])
    if values.get("first_published_year"):
        work["first_published_year"] = _year(values["first_published_year"])

    fmt = _format(values.get("format", ""), options.default_format)
    edition: dict[str, Any] = {"format": fmt}
    if values.get("isbn"):
        edition["isbn13"] = _isbn(values["isbn"])
    if values.get("publisher"):
        edition["publisher"] = values["publisher"][:300]
    if values.get("published_year"):
        edition["published_year"] = _year(values["published_year"])
    if values.get("language"):
        edition["language"] = _language(values["language"])
    if values.get("page_count"):
        pages = _int(values["page_count"])
        edition["page_count"] = pages if pages and 0 < pages <= 100000 else None

    item: dict[str, Any] | None = None
    unplaced = False
    if options.create_items:
        item = {"kind": "digital" if fmt in ("ebook", "audiobook") else "physical"}
        if values.get("shelf"):
            shelf_id = shelves.get(_path_key(values["shelf"]))
            if shelf_id:
                item["shelf_id"] = shelf_id
            else:
                unplaced = True
        if values.get("acquired_on"):
            item["acquired_on"] = _date(values["acquired_on"])
        if values.get("note"):
            item["note"] = values["note"]
        item = {k: v for k, v in item.items() if v is not None}
    payload = books.AddBook(
        work=books.NewWork.model_validate({k: v for k, v in work.items() if v is not None}),
        edition={k: v for k, v in edition.items() if v is not None},
        item=item,
    )
    return payload, unplaced


def columns(options: Options) -> dict[str, Target]:
    """The usable part of the mapping (column index → field); a title is required."""
    mapping = {c: t for c, t in options.mapping.items() if c.isdigit()}
    if "title" not in mapping.values():
        raise InvalidInput("map a column to the title", code="csv_no_title")
    return mapping


def run(
    ctx: Ctx,
    library_id: uuid.UUID,
    data: bytes,
    options: Options,
    *,
    dry_run: bool,
    progress: Callable[[int, int], None] | None = None,
) -> Result:
    """Import the rows (or, with ``dry_run``, only check them). The caller commits.

    ``progress`` is called with (rows done, all rows) after each row.
    """
    ctx.require(library_id, Role.editor)
    mapping = columns(options)
    table = read_table(data, options.encoding, options.delimiter)
    shelves = _shelves(ctx, library_id)
    isbns, works = _existing(ctx, library_id)
    result = Result()

    def fail(n: int, title: str, fields: list[str]) -> None:
        result.error_count += 1
        if len(result.errors) < MAX_ERRORS:
            code: Literal["no_title", "invalid"] = "invalid" if title else "no_title"
            result.errors.append(RowError(row=n, title=title[:200], code=code, fields=fields[:20]))

    outer = ctx.db.begin_nested()
    total = len(table.rows)
    for n, values in _rows(table, mapping):
        if progress and n > 2:
            progress(n - 2, total)
        title = values.get("title", "")
        if not title:
            fail(n, "", [])
            continue
        try:
            payload, unplaced = _payload(values, options, shelves)
        except ValidationError as e:
            fail(n, title, _loc(e.errors()))
            continue
        assert payload.work is not None
        assert payload.edition is not None
        isbn = payload.edition.get("isbn13")
        authors = [fold(a) for a in payload.work.authors] or [""]
        duplicate = (isbn is not None and isbn in isbns) or any(
            (fold(title), a) in works for a in authors
        )
        if duplicate and options.duplicates == "skip":
            result.duplicates += 1
            continue
        try:
            with ctx.db.begin_nested():
                books.add_book(ctx, library_id, payload)
        except InvalidInput as e:
            fail(n, title, _fields(e))
            continue
        result.created += 1
        result.unplaced += unplaced
        if isbn:
            isbns.add(isbn)
        works.update((fold(title), a) for a in authors)
    if progress:
        progress(total, total)
    if dry_run:
        outer.rollback()
    else:
        outer.commit()
        result.group_id = ctx.group_id if result.created else None
    return result
