"""Read-only queries for browsing the catalogue.

``browse`` returns one page of work "cards" (title, authors, cover, formats…)
with server-side filtering, sorting and a total count, so the UI can show a
virtualised list of tens of thousands of works. Text search uses folded
(diacritics-insensitive) LIKE matching for now; FTS5 replaces it in M3.
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

from sqlalchemy import ColumnElement, and_, exists, func, select

from polica import isbn as isbnlib
from polica.models import (
    Bookcase,
    Creator,
    Edition,
    EditionWork,
    Item,
    Room,
    Series,
    Shelf,
    Wish,
    Work,
    WorkContributor,
)
from polica.services.context import Ctx, Role
from polica.text import fold

Sort = Literal["title", "added", "year", "author"]


@dataclass
class Filters:
    q: str | None = None
    formats: list[str] = field(default_factory=list)
    audience: str | None = None
    series_id: uuid.UUID | None = None
    creator_id: uuid.UUID | None = None
    room_id: uuid.UUID | None = None
    shelf_id: uuid.UUID | None = None
    unplaced: bool = False  # works with a physical copy that has no shelf


@dataclass
class Card:
    id: uuid.UUID
    title: str
    subtitle: str | None
    authors: list[str]
    series_id: uuid.UUID | None
    series_name: str | None
    series_position: float | None
    year: int | None
    audience: str | None
    cover_id: uuid.UUID | None
    formats: list[str]
    item_count: int
    created_at: datetime


def _like(term: str) -> str:
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _alive_editions_of_work() -> Any:
    return (
        select(Edition.id)
        .join(EditionWork, EditionWork.edition_id == Edition.id)
        .where(EditionWork.work_id == Work.id, Edition.deleted_at.is_(None))
    )


def _conditions(f: Filters) -> list[ColumnElement[bool]]:
    conds: list[ColumnElement[bool]] = []
    if f.q:
        norm = isbnlib.normalize(f.q)
        if norm is not None:
            conds.append(_alive_editions_of_work().where(Edition.isbn13 == norm[0]).exists())
        else:
            for term in fold(f.q).split()[:8]:
                pattern = _like(term)
                author_match = exists(
                    select(WorkContributor.work_id)
                    .join(Creator, Creator.id == WorkContributor.creator_id)
                    .where(
                        WorkContributor.work_id == Work.id,
                        Creator.name_key.like(pattern, escape="\\"),
                    )
                )
                conds.append(Work.title_key.like(pattern, escape="\\") | author_match)
    if f.formats:
        conds.append(_alive_editions_of_work().where(Edition.format.in_(f.formats)).exists())
    if f.audience:
        conds.append(Work.audience == f.audience)
    if f.series_id:
        conds.append(Work.series_id == f.series_id)
    if f.creator_id:
        conds.append(
            exists(
                select(WorkContributor.work_id).where(
                    WorkContributor.work_id == Work.id,
                    WorkContributor.creator_id == f.creator_id,
                )
            )
        )
    item_on_work = (
        select(Item.id)
        .join(EditionWork, EditionWork.edition_id == Item.edition_id)
        .where(EditionWork.work_id == Work.id, Item.deleted_at.is_(None))
    )
    if f.shelf_id:
        conds.append(item_on_work.where(Item.shelf_id == f.shelf_id).exists())
    if f.room_id:
        shelves = (
            select(Shelf.id)
            .join(Bookcase, Bookcase.id == Shelf.bookcase_id)
            .where(Bookcase.room_id == f.room_id)
        )
        conds.append(item_on_work.where(Item.shelf_id.in_(shelves)).exists())
    if f.unplaced:
        conds.append(
            item_on_work.where(
                Item.kind == "physical", Item.shelf_id.is_(None), Item.ownership == "owned"
            ).exists()
        )
    return conds


def browse(
    ctx: Ctx,
    library_id: uuid.UUID,
    filters: Filters,
    *,
    sort: Sort = "title",
    descending: bool = False,
    limit: int = 100,
    offset: int = 0,
) -> tuple[int, list[Card]]:
    ctx.require(library_id, Role.viewer)
    where = and_(Work.library_id == library_id, Work.deleted_at.is_(None), *_conditions(filters))
    total = ctx.db.scalar(select(func.count()).select_from(Work).where(where)) or 0

    first_author = (
        select(Creator.name_key)
        .join(WorkContributor, WorkContributor.creator_id == Creator.id)
        .where(WorkContributor.work_id == Work.id, WorkContributor.role == "author")
        .order_by(WorkContributor.position)
        .limit(1)
        .scalar_subquery()
    )
    key: Any
    if sort == "added":
        key = Work.id  # UUIDv7: creation order
    elif sort == "year":
        key = Work.first_published_year
    elif sort == "author":
        key = first_author
    else:
        key = Work.title_key
    order = [key.desc().nulls_last() if descending else key.asc().nulls_last()]
    if sort != "added":
        order += [Work.title_key, Work.id]

    works = list(
        ctx.db.scalars(select(Work).where(where).order_by(*order).limit(limit).offset(offset))
    )
    return total, _cards(ctx, works)


def wishes(ctx: Ctx, library_id: uuid.UUID) -> list[tuple[Wish, Card]]:
    """All live wishes of the library with a card of the wished work."""
    ctx.require(library_id, Role.viewer)
    rows = ctx.db.execute(
        select(Wish, Work)
        .join(Work, Work.id == Wish.work_id)
        .where(
            Wish.library_id == library_id,
            Wish.deleted_at.is_(None),
            Work.deleted_at.is_(None),
        )
        .order_by(Wish.priority.desc(), Work.title_key, Wish.id)
    ).all()
    works = list({w.id: w for _, w in rows}.values())
    cards = {c.id: c for c in _cards(ctx, works)}
    return [(wish, cards[work.id]) for wish, work in rows]


def _cards(ctx: Ctx, works: list[Work]) -> list[Card]:
    if not works:
        return []
    ids = [w.id for w in works]

    authors: dict[uuid.UUID, list[str]] = defaultdict(list)
    for work_id, name in ctx.db.execute(
        select(WorkContributor.work_id, Creator.name)
        .join(Creator, Creator.id == WorkContributor.creator_id)
        .where(WorkContributor.work_id.in_(ids), WorkContributor.role == "author")
        .order_by(WorkContributor.work_id, WorkContributor.position)
    ):
        authors[work_id].append(name)

    formats: dict[uuid.UUID, list[str]] = defaultdict(list)
    covers: dict[uuid.UUID, uuid.UUID] = {}
    edition_work: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    for work_id, edition_id, fmt, cover_id in ctx.db.execute(
        select(EditionWork.work_id, Edition.id, Edition.format, Edition.cover_id)
        .join(Edition, Edition.id == EditionWork.edition_id)
        .where(EditionWork.work_id.in_(ids), Edition.deleted_at.is_(None))
        .order_by(Edition.id)
    ):
        if fmt not in formats[work_id]:
            formats[work_id].append(fmt)
        if cover_id is not None and work_id not in covers:
            covers[work_id] = cover_id
        edition_work[edition_id].append(work_id)

    counts: dict[uuid.UUID, int] = defaultdict(int)
    if edition_work:
        for edition_id, n in ctx.db.execute(
            select(Item.edition_id, func.count())
            .where(Item.edition_id.in_(list(edition_work)), Item.deleted_at.is_(None))
            .group_by(Item.edition_id)
        ):
            for work_id in edition_work[edition_id]:
                counts[work_id] += n

    series_ids = {w.series_id for w in works if w.series_id}
    series = (
        {s.id: s.name for s in ctx.db.scalars(select(Series).where(Series.id.in_(series_ids)))}
        if series_ids
        else {}
    )
    return [
        Card(
            id=w.id,
            title=w.title,
            subtitle=w.subtitle,
            authors=authors.get(w.id, []),
            series_id=w.series_id,
            series_name=series.get(w.series_id) if w.series_id else None,
            series_position=w.series_position,
            year=w.first_published_year,
            audience=w.audience,
            cover_id=covers.get(w.id),
            formats=formats.get(w.id, []),
            item_count=counts.get(w.id, 0),
            created_at=w.created_at,
        )
        for w in works
    ]


# ---------------------------------------------------------------- locations


@dataclass
class ShelfNode:
    id: uuid.UUID
    name: str
    position: int
    width_cm: float | None
    version: int
    item_count: int


@dataclass
class BookcaseNode:
    id: uuid.UUID
    name: str
    position: int
    note: str | None
    version: int
    shelves: list[ShelfNode]


@dataclass
class RoomNode:
    id: uuid.UUID
    name: str
    position: int
    note: str | None
    version: int
    bookcases: list[BookcaseNode]


@dataclass
class LocationTree:
    rooms: list[RoomNode]
    unplaced_items: int


def location_tree(ctx: Ctx, library_id: uuid.UUID) -> LocationTree:
    ctx.require(library_id, Role.viewer)
    alive_items = and_(Item.library_id == library_id, Item.deleted_at.is_(None))
    rows = ctx.db.execute(
        select(Item.shelf_id, func.count())
        .where(alive_items, Item.shelf_id.is_not(None))
        .group_by(Item.shelf_id)
    )
    counts: dict[uuid.UUID | None, int] = dict(rows.all())
    unplaced = (
        ctx.db.scalar(
            select(func.count())
            .select_from(Item)
            .where(
                alive_items,
                Item.shelf_id.is_(None),
                Item.kind == "physical",
                Item.ownership == "owned",
            )
        )
        or 0
    )

    def alive(model: Any) -> Any:
        return select(model).where(model.library_id == library_id, model.deleted_at.is_(None))

    shelves: dict[uuid.UUID, list[ShelfNode]] = defaultdict(list)
    for s in ctx.db.scalars(alive(Shelf).order_by(Shelf.position, Shelf.name)):
        shelves[s.bookcase_id].append(
            ShelfNode(s.id, s.name, s.position, s.width_cm, s.version, counts.get(s.id, 0))
        )
    bookcases: dict[uuid.UUID, list[BookcaseNode]] = defaultdict(list)
    for b in ctx.db.scalars(alive(Bookcase).order_by(Bookcase.position, Bookcase.name)):
        bookcases[b.room_id].append(
            BookcaseNode(b.id, b.name, b.position, b.note, b.version, shelves.get(b.id, []))
        )
    rooms = [
        RoomNode(r.id, r.name, r.position, r.note, r.version, bookcases.get(r.id, []))
        for r in ctx.db.scalars(alive(Room).order_by(Room.position, Room.name))
    ]
    return LocationTree(rooms=rooms, unplaced_items=unplaced)


@dataclass
class ShelfPath:
    shelf_id: uuid.UUID
    shelf: str
    bookcase_id: uuid.UUID
    bookcase: str
    room_id: uuid.UUID
    room: str


def shelf_paths(ctx: Ctx, library_id: uuid.UUID, shelf_ids: set[uuid.UUID]) -> list[ShelfPath]:
    """Human-readable location of shelves: room › bookcase › shelf."""
    ctx.require(library_id, Role.viewer)
    if not shelf_ids:
        return []
    rows = ctx.db.execute(
        select(Shelf.id, Shelf.name, Bookcase.id, Bookcase.name, Room.id, Room.name)
        .join(Bookcase, Bookcase.id == Shelf.bookcase_id)
        .join(Room, Room.id == Bookcase.room_id)
        .where(Shelf.library_id == library_id, Shelf.id.in_(shelf_ids))
    )
    return [ShelfPath(*row) for row in rows]
