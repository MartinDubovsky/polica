"""Reading and listening in the app: the place in a file, bookmarks, and how the
progress shows in readings.

Positions and bookmarks are personal and change all the time, so they are kept
without history or trash. The progress of the user's open reading follows the
position; that is not a change of the record either (no new version, no history)."""

import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from sqlalchemy import delete, func, or_, select, update

from polica.db import utcnow
from polica.models import (
    Bookmark,
    Edition,
    EditionWork,
    Item,
    ItemFile,
    Note,
    Person,
    Reading,
    ReadingParticipant,
    ReadingPosition,
    User,
    Work,
)
from polica.services import entities, files, libraries, reading
from polica.services.context import Ctx, Role, role_at_least
from polica.services.errors import InvalidInput, NotFound

AUDIO = ("mp3", "m4b")
MAX_BOOKMARKS = 500  # of one user in one file
RECORD_AFTER = 0.01  # progress that counts as having started the book
FINISHED = 0.99

Locator = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
Fraction = Annotated[float, Field(ge=0, le=1)]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PositionIn(_In):
    locator: Locator
    fraction: Fraction = 0.0  # computed on the server for audio
    speed: Annotated[float, Field(ge=0.5, le=3.5)] | None = None


class BookmarkIn(_In):
    locator: Locator
    fraction: Fraction = 0.0
    label: Annotated[str, StringConstraints(strip_whitespace=True, max_length=300)] = ""


@dataclass
class Book:
    """A file with the records above it."""

    file: ItemFile
    item: Item
    edition: Edition
    work: Work


def _user_id(ctx: Ctx) -> uuid.UUID:
    if ctx.actor.user_id is None:
        raise InvalidInput("a user is needed")
    return ctx.actor.user_id


def load(ctx: Ctx, library_id: uuid.UUID, file_id: uuid.UUID) -> Book:
    ctx.require(library_id, Role.viewer)
    row = ctx.db.execute(
        select(ItemFile, Item, Edition, Work)
        .join(Item, Item.id == ItemFile.item_id)
        .join(Edition, Edition.id == Item.edition_id)
        .join(EditionWork, EditionWork.edition_id == Edition.id)
        .join(Work, Work.id == EditionWork.work_id)
        .where(
            ItemFile.id == file_id,
            ItemFile.library_id == library_id,
            ItemFile.deleted_at.is_(None),
            Item.deleted_at.is_(None),
            Edition.deleted_at.is_(None),
            Work.deleted_at.is_(None),
        )
        .order_by(EditionWork.position)
        .limit(1)
    ).first()
    if row is None:
        raise NotFound("file not found")
    return Book(*row)


def parts(ctx: Ctx, book: Book) -> list[ItemFile]:
    """What is read together: an ebook file alone, all audio files of the copy in order."""
    if book.file.format not in AUDIO:
        return [book.file]
    return list(
        ctx.db.scalars(
            select(ItemFile)
            .where(
                ItemFile.item_id == book.item.id,
                ItemFile.format == book.file.format,
                ItemFile.deleted_at.is_(None),
            )
            .order_by(ItemFile.position, ItemFile.id)
        )
    )


def position_of(ctx: Ctx, book: Book) -> ReadingPosition | None:
    stmt = select(ReadingPosition).where(ReadingPosition.user_id == _user_id(ctx))
    if book.file.format in AUDIO:
        stmt = stmt.where(ReadingPosition.file_id.in_([f.id for f in parts(ctx, book)]))
    else:
        stmt = stmt.where(ReadingPosition.file_id == book.file.id)
    return ctx.db.scalars(stmt.order_by(ReadingPosition.updated_at.desc()).limit(1)).first()


def _audio_fraction(ctx: Ctx, book: Book, locator: str) -> tuple[str, float]:
    try:
        seconds = float(locator)
    except ValueError:
        seconds = -1.0
    if not 0 <= seconds < 10_000_000:  # also refuses nan and inf
        raise InvalidInput("the place in an audio file is a number of seconds", field="locator")
    before = total = 0.0
    for f in parts(ctx, book):
        if f.id == book.file.id:
            before = total
        total += f.duration_seconds or 0.0
    fraction = min(1.0, (before + seconds) / total) if total else 0.0
    return f"{seconds:.2f}", fraction


@dataclass
class Saved:
    position: ReadingPosition
    recorded: Reading | None  # a reading created by this change


def save_position(ctx: Ctx, library_id: uuid.UUID, file_id: uuid.UUID, data: PositionIn) -> Saved:
    book = load(ctx, library_id, file_id)
    locator, fraction = data.locator, data.fraction
    if book.file.format in AUDIO:
        locator, fraction = _audio_fraction(ctx, book, data.locator)
    row = position_of(ctx, book)
    ctx.db.execute(  # left over when files moved between copies
        delete(ReadingPosition).where(
            ReadingPosition.user_id == _user_id(ctx),
            ReadingPosition.file_id == book.file.id,
            ReadingPosition.id != (row.id if row else None),
        )
    )
    if row is None:
        row = ReadingPosition(
            library_id=library_id,
            user_id=_user_id(ctx),
            item_id=book.item.id,
            start_fraction=fraction,
        )
        ctx.db.add(row)
    elif fraction < row.start_fraction:
        row.start_fraction = fraction  # went back: the progress counts from there
    row.file_id, row.item_id = book.file.id, book.item.id
    row.locator, row.fraction = locator, fraction
    row.updated_at = utcnow()  # also when the place is the same
    if data.speed is not None:
        row.speed = data.speed
    ctx.db.flush()
    return Saved(row, _mirror(ctx, book, row))


def _my_readings(ctx: Ctx, work_id: uuid.UUID, person_id: uuid.UUID) -> list[Reading]:
    """The user's readings of a work, the newest first, those in the trash too."""
    return list(
        ctx.db.scalars(
            select(Reading)
            .join(ReadingParticipant, ReadingParticipant.reading_id == Reading.id)
            .where(
                Reading.work_id == work_id,
                ReadingParticipant.person_id == person_id,
            )
            .order_by(Reading.id.desc())
        )
    )


def _today(ctx: Ctx) -> Any:
    user = ctx.db.get(User, _user_id(ctx))
    return datetime.now(ZoneInfo(user.timezone if user and user.timezone else "UTC")).date()


def _mirror(ctx: Ctx, book: Book, row: ReadingPosition) -> Reading | None:
    """Show the progress in the user's open reading of the book. The first real
    progress in a book the user has never read records a new reading; one that the
    user threw away is not written down again."""
    person: Person | None = libraries.my_person(ctx, row.library_id)
    if person is None:
        return None
    mine = _my_readings(ctx, book.work.id, person.id)
    current = next((r for r in mine if r.status == "reading" and not r.deleted_at), None)
    created = None
    if (
        not mine
        and row.fraction - row.start_fraction >= RECORD_AFTER
        and role_at_least(ctx.role_in(row.library_id) or "viewer", Role.editor)
    ):
        created = current = entities.create(
            ctx,
            reading.READING,
            row.library_id,
            {
                "work_id": book.work.id,
                "edition_id": book.edition.id,
                "item_id": book.item.id,
                "started_on": _today(ctx),
                "participants": [
                    {
                        "person_id": person.id,
                        "role": "listener" if book.file.format in AUDIO else "reader",
                    }
                ],
            },
        )
    if current is None:
        return None
    values: dict[str, Any] = {"progress_percent": int(row.fraction * 100)}
    page = row.locator.removeprefix("page:")
    if book.file.format == "pdf" and page.isdigit():
        values["progress_page"] = min(int(page), 100_000)
    if any(getattr(current, k) != v for k, v in values.items()):
        ctx.db.execute(
            update(Reading)
            .where(Reading.id == current.id)
            .values(**values, updated_at=Reading.updated_at)
            .execution_options(synchronize_session=False)
        )
        ctx.db.expire(current)
    return created


# ---------------------------------------------------------------- opening a book


@dataclass
class OpenBook:
    book: Book
    parts: list[ItemFile]
    position: ReadingPosition | None
    bookmarks: list[Bookmark]
    highlights: list[Note]
    person: Person | None
    reading: Reading | None  # the user's open reading of the work
    read_before: bool


def open_book(ctx: Ctx, library_id: uuid.UUID, file_id: uuid.UUID) -> OpenBook:
    """Everything the reader or the player needs besides the file itself."""
    book = load(ctx, library_id, file_id)
    together = parts(ctx, book)
    ids = [f.id for f in together]
    person = libraries.my_person(ctx, library_id)
    mine = _my_readings(ctx, book.work.id, person.id) if person else []
    mine = [r for r in mine if not r.deleted_at]
    user = _user_id(ctx)
    notes = ctx.db.scalars(
        select(Note)
        .where(
            Note.library_id == library_id,
            Note.work_id == book.work.id,
            Note.deleted_at.is_(None),
            or_(Note.owner_user_id.is_(None), Note.owner_user_id == user),
        )
        .order_by(Note.id)
    )
    wanted = {str(i) for i in ids}
    return OpenBook(
        book=book,
        parts=together,
        position=position_of(ctx, book),
        bookmarks=list(
            ctx.db.scalars(
                select(Bookmark)
                .where(Bookmark.user_id == user, Bookmark.file_id.in_(ids))
                .order_by(Bookmark.fraction, Bookmark.id)
            )
        ),
        highlights=[n for n in notes if (n.anchor or {}).get("file_id") in wanted],
        person=person,
        reading=next((r for r in mine if r.status == "reading"), None),
        read_before=any(r.status == "finished" for r in mine),
    )


@dataclass
class Current:
    position: ReadingPosition
    file: ItemFile
    work: Work


def recent(ctx: Ctx, library_id: uuid.UUID, limit: int = 20) -> list[Current]:
    """Books the user is in the middle of, the last opened first."""
    ctx.require(library_id, Role.viewer)
    rows = ctx.db.execute(
        select(ReadingPosition, ItemFile, Work)
        .join(ItemFile, ItemFile.id == ReadingPosition.file_id)
        .join(Item, Item.id == ItemFile.item_id)
        .join(Edition, Edition.id == Item.edition_id)
        .join(EditionWork, EditionWork.edition_id == Edition.id)
        .join(Work, Work.id == EditionWork.work_id)
        .where(
            ReadingPosition.user_id == _user_id(ctx),
            ReadingPosition.library_id == library_id,
            ReadingPosition.fraction < FINISHED,
            EditionWork.position == 0,
            *(x.deleted_at.is_(None) for x in (ItemFile, Item, Edition, Work)),
        )
        .order_by(ReadingPosition.updated_at.desc())
        .limit(limit * 2)
    ).all()
    person = libraries.my_person(ctx, library_id)
    out = []
    for position, file, work in rows:
        mine = _my_readings(ctx, work.id, person.id) if person else []
        # closed since (on paper, or by hand): no longer a book in progress
        closed = [r for r in mine if r.status != "reading" and r.updated_at > position.updated_at]
        if closed and not any(r.status == "reading" for r in mine):
            continue
        out.append(Current(position, file, work))
    return out[:limit]


def positions_of_work(ctx: Ctx, library_id: uuid.UUID, work_id: uuid.UUID) -> list[ReadingPosition]:
    ids = [f.id for f in files.files_of_work(ctx, library_id, work_id)]
    if not ids or ctx.actor.user_id is None:
        return []
    return list(
        ctx.db.scalars(
            select(ReadingPosition).where(
                ReadingPosition.user_id == ctx.actor.user_id, ReadingPosition.file_id.in_(ids)
            )
        )
    )


# ---------------------------------------------------------------- bookmarks


def add_bookmark(ctx: Ctx, library_id: uuid.UUID, file_id: uuid.UUID, data: BookmarkIn) -> Bookmark:
    book = load(ctx, library_id, file_id)
    user = _user_id(ctx)
    locator, fraction = data.locator, data.fraction
    if book.file.format in AUDIO:
        locator, fraction = _audio_fraction(ctx, book, data.locator)
    mine = (Bookmark.user_id == user, Bookmark.file_id == book.file.id)
    same = ctx.db.scalars(select(Bookmark).where(*mine, Bookmark.locator == locator)).first()
    if same is not None:
        return same
    if (ctx.db.scalar(select(func.count()).where(*mine)) or 0) >= MAX_BOOKMARKS:
        raise InvalidInput("too many bookmarks", code="too_many_bookmarks")
    row = Bookmark(
        library_id=library_id,
        user_id=user,
        file_id=book.file.id,
        locator=locator,
        fraction=fraction,
        label=data.label,
    )
    ctx.db.add(row)
    ctx.db.flush()
    return row


def delete_bookmark(ctx: Ctx, library_id: uuid.UUID, bookmark_id: uuid.UUID) -> None:
    ctx.require(library_id, Role.viewer)
    row = ctx.db.get(Bookmark, bookmark_id)
    if row is None or row.library_id != library_id or row.user_id != ctx.actor.user_id:
        raise NotFound("bookmark not found")
    ctx.db.delete(row)
    ctx.db.flush()


# ---------------------------------------------------------------- export and import


def export_rows(ctx: Ctx, library_id: uuid.UUID, file_ids: set[uuid.UUID]) -> list[dict[str, Any]]:
    """The user's own places and bookmarks in the exported files."""
    ctx.require(library_id, Role.viewer)
    user = _user_id(ctx)
    rows: list[dict[str, Any]] = []
    for p in ctx.db.scalars(
        select(ReadingPosition).where(
            ReadingPosition.user_id == user, ReadingPosition.library_id == library_id
        )
    ):
        if p.file_id in file_ids:
            rows.append(
                {
                    "kind": "position",
                    "file_id": str(p.file_id),
                    "locator": p.locator,
                    "fraction": p.fraction,
                    "speed": p.speed,
                }
            )
    for b in ctx.db.scalars(
        select(Bookmark).where(Bookmark.user_id == user, Bookmark.library_id == library_id)
    ):
        if b.file_id in file_ids:
            rows.append(
                {
                    "kind": "bookmark",
                    "file_id": str(b.file_id),
                    "locator": b.locator,
                    "fraction": b.fraction,
                    "label": b.label,
                }
            )
    return rows


def import_rows(ctx: Ctx, library_id: uuid.UUID, rows: object, ids: dict[str, str]) -> None:
    """Places and bookmarks from an export; ``ids`` maps its file ids to the new ones.
    Anything invalid is left out."""
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict) or str(row.get("file_id")) not in ids:
            continue
        file = ctx.db.get(ItemFile, uuid.UUID(ids[str(row["file_id"])]))
        data = {k: v for k, v in row.items() if k not in ("kind", "file_id")}
        try:
            if file is None:
                continue
            if row.get("kind") == "bookmark":
                add_bookmark(ctx, library_id, file.id, BookmarkIn.model_validate(data))
                continue
            place = PositionIn.model_validate(data)
        except ValidationError, InvalidInput, NotFound:
            continue
        # no reading comes from this: readings are in the export themselves
        ctx.db.add(
            ReadingPosition(
                library_id=library_id,
                user_id=_user_id(ctx),
                item_id=file.item_id,
                file_id=file.id,
                locator=place.locator,
                fraction=place.fraction,
                start_fraction=place.fraction,
                speed=place.speed,
            )
        )
        ctx.db.flush()
