"""Read-only queries for browsing the catalogue.

``browse`` returns one page of work "cards" (title, authors, cover, formats…)
with server-side filtering, sorting and a total count, so the UI can show a
virtualised list of tens of thousands of works. Text search uses the FTS5
index (``polica.search``); filters use the filter tree (``services.filters``).
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from sqlalchemy import and_, func, or_, select

from polica import genres
from polica.models import (
    Bookcase,
    Creator,
    Edition,
    EditionWork,
    Item,
    ListEntry,
    Room,
    Series,
    Shelf,
    ShelfPhoto,
    Wish,
    Work,
    WorkContributor,
    WorkGenre,
    WorkList,
    WorkSubject,
)
from polica.search import matching_works
from polica.services import entities
from polica.services.context import Ctx, Role
from polica.services.errors import InvalidInput
from polica.services.filters import Group, compile_filter
from polica.services.organize import LIST
from polica.text import fold

Sort = Literal["title", "added", "year", "author", "list", "community_rating"]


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


def browse(
    ctx: Ctx,
    library_id: uuid.UUID,
    group: Group | None,
    *,
    sort: Sort = "title",
    descending: bool = False,
    list_id: uuid.UUID | None = None,
    limit: int = 100,
    offset: int = 0,
) -> tuple[int, list[Card]]:
    """One page of works matching the filter tree, with the total count."""
    ctx.require(library_id, Role.viewer)
    where = and_(
        Work.library_id == library_id,
        Work.deleted_at.is_(None),
        compile_filter(ctx, library_id, group),
    )
    total = ctx.db.scalar(select(func.count()).select_from(Work).where(where)) or 0

    stmt = select(Work).where(where)
    key: Any
    if sort == "list":
        if list_id is None:
            raise InvalidInput("sorting by list order needs a list", field="list")
        entities.load(ctx, LIST, library_id, list_id)  # visible to the user
        stmt = stmt.join(
            ListEntry, and_(ListEntry.work_id == Work.id, ListEntry.list_id == list_id)
        )
        key = ListEntry.position
    elif sort == "added":
        key = Work.id  # UUIDv7: creation order
    elif sort == "year":
        key = Work.first_published_year
    elif sort == "author":
        key = (
            select(Creator.name_key)
            .join(WorkContributor, WorkContributor.creator_id == Creator.id)
            .where(WorkContributor.work_id == Work.id, WorkContributor.role == "author")
            .order_by(WorkContributor.position)
            .limit(1)
            .scalar_subquery()
        )
    elif sort == "community_rating":
        # the edition rated by the most readers (see export.details)
        key = (
            select(Edition.community_rating)
            .join(EditionWork, EditionWork.edition_id == Edition.id)
            .where(
                EditionWork.work_id == Work.id,
                Edition.deleted_at.is_(None),
                Edition.community_rating.is_not(None),
            )
            .order_by(Edition.community_rating_count.desc())
            .limit(1)
            .scalar_subquery()
        )
    else:
        key = Work.title_key
    order = [key.desc().nulls_last() if descending else key.asc().nulls_last()]
    if sort not in ("added", "list"):
        order += [Work.title_key, Work.id]

    works = list(ctx.db.scalars(stmt.order_by(*order).limit(limit).offset(offset)))
    return total, cards(ctx, works)


def browse_ids(
    ctx: Ctx, library_id: uuid.UUID, group: Group | None, *, limit: int
) -> tuple[int, list[uuid.UUID]]:
    """Ids of the works matching the filter tree (for "select all"), with the total."""
    ctx.require(library_id, Role.viewer)
    where = and_(
        Work.library_id == library_id,
        Work.deleted_at.is_(None),
        compile_filter(ctx, library_id, group),
    )
    total = ctx.db.scalar(select(func.count()).select_from(Work).where(where)) or 0
    ids = list(ctx.db.scalars(select(Work.id).where(where).order_by(Work.title_key).limit(limit)))
    return total, ids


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
    by_id = {c.id: c for c in cards(ctx, works)}
    return [(wish, by_id[work.id]) for wish, work in rows]


def cards(ctx: Ctx, works: list[Work]) -> list[Card]:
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
    photo_media_id: uuid.UUID | None = None  # newest photo of the whole bookcase
    queued_photos: int = 0  # photos waiting for Claude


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
    queued_photos: int = 0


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
    display: dict[uuid.UUID, uuid.UUID] = {}
    queued: dict[uuid.UUID, int] = defaultdict(int)
    for bookcase_id, shelf_id, media_id, status in ctx.db.execute(
        select(ShelfPhoto.bookcase_id, ShelfPhoto.shelf_id, ShelfPhoto.media_id, ShelfPhoto.status)
        .where(ShelfPhoto.library_id == library_id, ShelfPhoto.deleted_at.is_(None))
        .order_by(ShelfPhoto.created_at.desc(), ShelfPhoto.id.desc())
    ).all():
        if shelf_id is None:
            display.setdefault(bookcase_id, media_id)
        if status == "queued":
            queued[bookcase_id] += 1
    bookcases: dict[uuid.UUID, list[BookcaseNode]] = defaultdict(list)
    for b in ctx.db.scalars(alive(Bookcase).order_by(Bookcase.position, Bookcase.name)):
        bookcases[b.room_id].append(
            BookcaseNode(
                b.id,
                b.name,
                b.position,
                b.note,
                b.version,
                shelves.get(b.id, []),
                display.get(b.id),
                queued.get(b.id, 0),
            )
        )
    rooms = [
        RoomNode(r.id, r.name, r.position, r.note, r.version, bookcases.get(r.id, []))
        for r in ctx.db.scalars(alive(Room).order_by(Room.position, Room.name))
    ]
    return LocationTree(rooms=rooms, unplaced_items=unplaced, queued_photos=sum(queued.values()))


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


# ---------------------------------------------------------------- global search


@dataclass
class Hit:
    id: uuid.UUID
    name: str
    detail: str | None = None


@dataclass
class SearchResult:
    works: list[Card]
    work_total: int
    creators: list[Hit]
    series: list[Hit]
    shelves: list[Hit]
    lists: list[Hit]


def _matches(terms: list[str], *texts: str | None) -> bool:
    hay = fold(" ".join(t for t in texts if t))
    return all(t in hay for t in terms)


def global_search(ctx: Ctx, library_id: uuid.UUID, q: str, limit: int = 8) -> SearchResult:
    """Quick search across works, authors, series, shelves and lists (Ctrl+K)."""
    ctx.require(library_id, Role.viewer)
    terms = fold(q).split()[:8]
    empty = SearchResult([], 0, [], [], [], [])
    if not terms:
        return empty

    ids = matching_works(library_id, q)
    works: list[Work] = []
    total = 0
    if ids is not None:
        alive = and_(Work.library_id == library_id, Work.deleted_at.is_(None))
        found = list(ctx.db.scalars(ids.limit(200)))
        by_id = {w.id: w for w in ctx.db.scalars(select(Work).where(alive, Work.id.in_(found)))}
        ranked = [by_id[i] for i in found if i in by_id]
        works, total = ranked[:limit], len(ranked)

    creator_cond = [Creator.name_key.like(f"%{t}%", escape="\\") for t in map(_escape, terms)]
    creators = [
        Hit(c.id, c.name)
        for c in ctx.db.scalars(
            select(Creator)
            .where(Creator.library_id == library_id, Creator.deleted_at.is_(None), *creator_cond)
            .order_by(Creator.name_key)
            .limit(limit)
        )
    ]
    series = [
        Hit(sid, name)
        for sid, name in ctx.db.execute(
            select(Series.id, Series.name)
            .where(Series.library_id == library_id, Series.deleted_at.is_(None))
            .order_by(Series.name)
        )
        if _matches(terms, name)
    ][:limit]
    shelves = []
    for shelf_id, shelf, bookcase, room in ctx.db.execute(
        select(Shelf.id, Shelf.name, Bookcase.name, Room.name)
        .join(Bookcase, Bookcase.id == Shelf.bookcase_id)
        .join(Room, Room.id == Bookcase.room_id)
        .where(
            Shelf.library_id == library_id,
            Shelf.deleted_at.is_(None),
            Bookcase.deleted_at.is_(None),
            Room.deleted_at.is_(None),
        )
        .order_by(Room.position, Bookcase.position, Shelf.position)
    ):
        if _matches(terms, shelf, bookcase, room):
            shelves.append(Hit(shelf_id, shelf, f"{room} › {bookcase}"))
    lists = [
        Hit(lid, name)
        for lid, name in ctx.db.execute(
            select(WorkList.id, WorkList.name)
            .where(
                WorkList.library_id == library_id,
                WorkList.deleted_at.is_(None),
                or_(
                    WorkList.owner_user_id.is_(None),
                    WorkList.owner_user_id == ctx.actor.user_id,
                ),
            )
            .order_by(WorkList.name)
        )
        if _matches(terms, name)
    ][:limit]
    return SearchResult(cards(ctx, works), total, creators, series, shelves[:limit], lists)


def _escape(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# ---------------------------------------------------------------- facets

FacetField = Literal["creator", "series", "genre", "subject", "language"]


@dataclass
class Facet:
    value: str
    label: str
    count: int


def facets(
    ctx: Ctx,
    library_id: uuid.UUID,
    field: FacetField,
    q: str = "",
    values: list[str] | None = None,
    limit: int = 30,
) -> list[Facet]:
    """Values a filter can pick from, with the number of works for each.

    ``q`` narrows the values (diacritics-insensitive); ``values`` returns exactly
    those values instead, so the UI can show labels for a saved filter.
    """
    ctx.require(library_id, Role.viewer)
    alive = and_(Work.library_id == library_id, Work.deleted_at.is_(None))
    count = func.count(func.distinct(Work.id))
    stmt: Any
    match field:
        case "creator":
            stmt = (
                select(Creator.id, Creator.name, count)
                .join(WorkContributor, WorkContributor.creator_id == Creator.id)
                .join(Work, Work.id == WorkContributor.work_id)
                .where(alive, Creator.deleted_at.is_(None))
                .group_by(Creator.id, Creator.name)
            )
        case "series":
            stmt = (
                select(Series.id, Series.name, count)
                .join(Work, Work.series_id == Series.id)
                .where(alive, Series.deleted_at.is_(None))
                .group_by(Series.id, Series.name)
            )
        case "genre":  # the label stays a code: clients name genres in the user's language
            stmt = (
                select(WorkGenre.genre, WorkGenre.genre, count)
                .join(Work, Work.id == WorkGenre.work_id)
                .where(alive)
                .group_by(WorkGenre.genre)
            )
        case "subject":
            stmt = (
                select(WorkSubject.name, WorkSubject.name, count)
                .join(Work, Work.id == WorkSubject.work_id)
                .where(alive)
                .group_by(WorkSubject.name)
            )
        case "language":
            stmt = (
                select(Edition.language, Edition.language, count)
                .join(EditionWork, EditionWork.edition_id == Edition.id)
                .join(Work, Work.id == EditionWork.work_id)
                .where(alive, Edition.deleted_at.is_(None), Edition.language.is_not(None))
                .group_by(Edition.language)
            )
    rows = [Facet(str(v), str(label), n) for v, label, n in ctx.db.execute(stmt)]
    if values is not None:
        wanted = set(values)
        return [f for f in rows if f.value in wanted]
    terms = fold(q).split()
    if terms:
        rows = [
            f
            for f in rows
            if _matches(terms, genres.search_text([f.value]) if field == "genre" else f.label)
        ]
    rows.sort(key=lambda f: (-f.count, fold(f.label)))
    return rows[: max(1, min(limit, 200))]
