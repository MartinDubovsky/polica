"""Exports of the works that match a filter: rows for CSV and the print view.

``work_rows`` walks the filtered, sorted works in batches (the same query as the
library view) and adds what a table of books needs: ISBNs, publishers, where the
copies stand, who read the book. Values stay raw (codes, lists); the API turns
them into text in the user's language.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from sqlalchemy import select

from polica.models import (
    Bookcase,
    Edition,
    EditionWork,
    Item,
    Person,
    Reading,
    ReadingParticipant,
    Room,
    Shelf,
    WorkGenre,
    WorkSubject,
)
from polica.services import browse
from polica.services.browse import Card, Sort
from polica.services.context import Ctx, Role
from polica.services.filters import Group

BATCH = 500
MAX_WORKS = 50_000

Column = Literal[
    "title",
    "subtitle",
    "authors",
    "series",
    "series_position",
    "year",
    "audience",
    "genres",
    "subjects",
    "formats",
    "isbn",
    "publisher",
    "language",
    "pages",
    "copies",
    "location",
    "added",
    "read_by",
    "last_read",
    "rating",
    "community_rating",
    "id",
]
COLUMNS: tuple[Column, ...] = (
    "title",
    "subtitle",
    "authors",
    "series",
    "series_position",
    "year",
    "audience",
    "genres",
    "subjects",
    "formats",
    "isbn",
    "publisher",
    "language",
    "pages",
    "copies",
    "location",
    "added",
    "read_by",
    "last_read",
    "rating",
    "community_rating",
    "id",
)
DEFAULT_COLUMNS: tuple[Column, ...] = (
    "title",
    "authors",
    "series",
    "series_position",
    "year",
    "formats",
    "isbn",
    "publisher",
    "copies",
    "location",
    "read_by",
)


@dataclass
class WorkRow:
    card: Card
    genres: list[str] = field(default_factory=list)  # codes
    subjects: list[str] = field(default_factory=list)
    isbns: list[str] = field(default_factory=list)
    publishers: list[str] = field(default_factory=list)
    languages: list[str] = field(default_factory=list)
    pages: int | None = None
    locations: list[str] = field(default_factory=list)  # "Room › Bookcase › Shelf"
    read_by: list[str] = field(default_factory=list)
    last_read: date | None = None
    rating: float | None = None
    # readers' rating from Obálky knih: of the edition rated by the most readers
    community_rating: float | None = None
    community_rating_count: int | None = None


def _add(values: list[str], value: str | None) -> None:
    if value and value not in values:
        values.append(value)


def details(ctx: Ctx, library_id: uuid.UUID, cards: list[Card]) -> list[WorkRow]:
    """Subjects, ISBNs, places, readers… of the given cards (one query per kind)."""
    rows = {c.id: WorkRow(c) for c in cards}
    ids = list(rows)
    db = ctx.db

    for work_id, genre in db.execute(
        select(WorkGenre.work_id, WorkGenre.genre)
        .where(WorkGenre.work_id.in_(ids))
        .order_by(WorkGenre.genre)
    ):
        rows[work_id].genres.append(genre)

    for work_id, name in db.execute(
        select(WorkSubject.work_id, WorkSubject.name)
        .where(WorkSubject.work_id.in_(ids))
        .order_by(WorkSubject.name)
    ):
        rows[work_id].subjects.append(name)

    edition_work: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    for work_id, e in db.execute(
        select(EditionWork.work_id, Edition)
        .join(Edition, Edition.id == EditionWork.edition_id)
        .where(EditionWork.work_id.in_(ids), Edition.deleted_at.is_(None))
        .order_by(Edition.id)
    ):
        row = rows[work_id]
        _add(row.isbns, e.isbn13 or e.isbn10)
        _add(row.publishers, e.publisher)
        _add(row.languages, e.language)
        if e.page_count and e.format != "audiobook":
            row.pages = max(row.pages or 0, e.page_count)
        if e.community_rating is not None and (e.community_rating_count or 0) > (
            row.community_rating_count or 0
        ):
            row.community_rating = e.community_rating
            row.community_rating_count = e.community_rating_count
        edition_work[e.id].append(work_id)

    if edition_work:
        place = (
            select(Item.edition_id, Room.name, Bookcase.name, Shelf.name)
            .join(Shelf, Shelf.id == Item.shelf_id)
            .join(Bookcase, Bookcase.id == Shelf.bookcase_id)
            .join(Room, Room.id == Bookcase.room_id)
            .where(
                Item.edition_id.in_(list(edition_work)),
                Item.deleted_at.is_(None),
                Shelf.deleted_at.is_(None),
                Bookcase.deleted_at.is_(None),
                Room.deleted_at.is_(None),
            )
            .order_by(Room.position, Bookcase.position, Shelf.position)
        )
        for edition_id, room, bookcase, shelf in db.execute(place):
            for work_id in edition_work[edition_id]:
                _add(rows[work_id].locations, f"{room} › {bookcase} › {shelf}")

    ratings: dict[uuid.UUID, list[int]] = defaultdict(list)
    readings = list(
        db.execute(
            select(Reading.id, Reading.work_id, Reading.finished_on, Reading.rating).where(
                Reading.work_id.in_(ids),
                Reading.deleted_at.is_(None),
                Reading.status == "finished",
            )
        )
    )
    readers: dict[uuid.UUID, list[str]] = defaultdict(list)
    if readings:
        for reading_id, name in db.execute(
            select(ReadingParticipant.reading_id, Person.name)
            .join(Person, Person.id == ReadingParticipant.person_id)
            .where(
                ReadingParticipant.reading_id.in_([r[0] for r in readings]),
                Person.deleted_at.is_(None),
            )
            .order_by(ReadingParticipant.position)
        ):
            readers[reading_id].append(name)
    for reading_id, work_id, finished_on, rating in readings:
        row = rows[work_id]
        for name in readers[reading_id]:
            _add(row.read_by, name)
        if finished_on and (row.last_read is None or finished_on > row.last_read):
            row.last_read = finished_on
        if rating:
            ratings[work_id].append(rating)
    for work_id, values in ratings.items():
        rows[work_id].rating = round(sum(values) / len(values), 1)

    return [rows[c.id] for c in cards]


def work_rows(
    ctx: Ctx,
    library_id: uuid.UUID,
    group: Group | None,
    *,
    sort: Sort = "title",
    descending: bool = False,
    list_id: uuid.UUID | None = None,
    limit: int = MAX_WORKS,
) -> Iterator[WorkRow]:
    """All works matching the filter, in the library's order, with their details."""
    ctx.require(library_id, Role.viewer)
    offset = 0
    while offset < limit:
        _, cards = browse.browse(
            ctx,
            library_id,
            group,
            sort=sort,
            descending=descending,
            list_id=list_id,
            limit=min(BATCH, limit - offset),
            offset=offset,
        )
        if not cards:
            return
        yield from details(ctx, library_id, cards)
        offset += len(cards)
        if len(cards) < BATCH:
            return
