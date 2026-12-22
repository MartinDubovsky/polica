"""Browsing: work cards with filters, work detail and the location tree."""

import json
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field

from polica.api.deps import CtxDep
from polica.api.entities import out_model, to_out
from polica.models import Creator, Series
from polica.services import browse as svc
from polica.services import (
    bulk,
    catalog,
    export,
    files,
    filters,
    libraries,
    notes,
    organize,
    reader,
    reading,
)
from polica.services.catalog import Audience, Format
from polica.services.context import Role
from polica.services.errors import InvalidInput
from polica.services.filters import Group

router = APIRouter(prefix="/libraries/{library_id}", tags=["browse"])

WorkOut = out_model(catalog.WORK)
ReadingOut = out_model(reading.READING)
LoanOut = out_model(reading.LOAN)
NoteOut = out_model(notes.NOTE)
FileOut = out_model(files.FILE)
EditionOut = out_model(catalog.EDITION)
ItemOut = out_model(catalog.ITEM)
CreatorOut = out_model(catalog.CREATOR)
SeriesOut = out_model(catalog.SERIES)


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class WorkDetails(BaseModel):
    """More about a work, for the table columns (``details=true``)."""

    genres: list[str]
    subjects: list[str]
    isbns: list[str]
    publishers: list[str]
    languages: list[str]
    pages: int | None
    locations: list[str]
    read_by: list[str]
    last_read: date | None
    rating: float | None
    community_rating: float | None
    community_rating_count: int | None
    added: date


class WorkCard(_Out):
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
    details: WorkDetails | None = None


class BrowsePage(BaseModel):
    total: int
    offset: int
    items: list[WorkCard]


class ShelfPathOut(_Out):
    shelf_id: uuid.UUID
    shelf: str
    bookcase_id: uuid.UUID
    bookcase: str
    room_id: uuid.UUID
    room: str


class ListRef(_Out):
    id: uuid.UUID
    name: str
    personal: bool


class FilePosition(_Out):
    """How far the signed-in user is in a file."""

    file_id: uuid.UUID
    fraction: float
    updated_at: datetime


class WorkDetail(BaseModel):
    work: WorkOut  # type: ignore[valid-type]
    series: SeriesOut | None  # type: ignore[valid-type]
    creators: list[CreatorOut]  # type: ignore[valid-type]
    editions: list[EditionOut]  # type: ignore[valid-type]
    items: list[ItemOut]  # type: ignore[valid-type]
    shelves: list[ShelfPathOut]
    lists: list[ListRef]
    readings: list[ReadingOut]  # type: ignore[valid-type]
    loans: list[LoanOut]  # type: ignore[valid-type]
    notes: list[NoteOut]  # type: ignore[valid-type]
    files: list[FileOut]  # type: ignore[valid-type]
    positions: list[FilePosition]


class ShelfNode(_Out):
    id: uuid.UUID
    name: str
    position: int
    width_cm: float | None
    version: int
    item_count: int


class BookcaseNode(_Out):
    id: uuid.UUID
    name: str
    position: int
    note: str | None
    version: int
    shelves: list[ShelfNode]
    photo_media_id: uuid.UUID | None
    queued_photos: int


class RoomNode(_Out):
    id: uuid.UUID
    name: str
    position: int
    note: str | None
    version: int
    bookcases: list[BookcaseNode]


class LocationTree(_Out):
    rooms: list[RoomNode]
    unplaced_items: int
    queued_photos: int


def _filter_from_query(
    raw: str | None,
    q: str | None,
    formats: list[str],
    audience: str | None,
    series_id: uuid.UUID | None,
    creator_id: uuid.UUID | None,
    room_id: uuid.UUID | None,
    shelf_id: uuid.UUID | None,
    list_ids: list[uuid.UUID],
    unplaced: bool,
) -> Group:
    """Simple query parameters (quick filters) AND the full filter tree."""
    items: list[Any] = []
    if raw:
        try:
            items.append(json.loads(raw))
        except ValueError:
            raise InvalidInput("invalid filter", field="filter") from None
    if q and q.strip():
        items.append({"field": "q", "values": [q.strip()]})
    simple: list[tuple[str, list[Any]]] = [
        ("format", list(formats)),
        ("audience", [audience] if audience else []),
        ("series", [str(series_id)] if series_id else []),
        ("creator", [str(creator_id)] if creator_id else []),
        ("room", [str(room_id)] if room_id else []),
        ("shelf", [str(shelf_id)] if shelf_id else []),
    ]
    items += [{"field": f, "values": v} for f, v in simple if v]
    # several lists: the work must be on all of them (the tree allows OR / NOT)
    items += [{"field": "list", "values": [str(i)]} for i in list_ids]
    if unplaced:
        items.append({"field": "unplaced"})
    return filters.parse({"op": "and", "items": items})


def work_filter(
    filter: str | None = Query(None, max_length=20_000, description="Filter tree as JSON"),
    q: str | None = Query(None, max_length=300),
    format: list[Format] = Query(default_factory=list),
    audience: Audience | None = None,
    series_id: uuid.UUID | None = None,
    creator_id: uuid.UUID | None = None,
    room_id: uuid.UUID | None = None,
    shelf_id: uuid.UUID | None = None,
    list: list[uuid.UUID] = Query(default_factory=list),
    unplaced: bool = False,
) -> FilterQuery:
    """The library filter from query parameters (same as ``/browse``)."""
    group = _filter_from_query(
        filter,
        q,
        [str(f) for f in format],
        audience,
        series_id,
        creator_id,
        room_id,
        shelf_id,
        list,
        unplaced,
    )
    return FilterQuery(group, list)


@dataclass
class FilterQuery:
    group: Group
    lists: list[uuid.UUID]  # the first one gives the order for ``sort=list``

    @property
    def list_id(self) -> uuid.UUID | None:
        return self.lists[0] if self.lists else None


WorkFilter = Annotated[FilterQuery, Depends(work_filter)]


@router.get("/browse", response_model=BrowsePage)
def browse(
    library_id: uuid.UUID,
    ctx: CtxDep,
    filter: str | None = Query(None, max_length=20_000, description="Filter tree as JSON"),
    q: str | None = Query(None, max_length=300),
    format: list[Format] = Query(default_factory=list),
    audience: Audience | None = None,
    series_id: uuid.UUID | None = None,
    creator_id: uuid.UUID | None = None,
    room_id: uuid.UUID | None = None,
    shelf_id: uuid.UUID | None = None,
    list: list[uuid.UUID] = Query(default_factory=list),
    unplaced: bool = False,
    sort: svc.Sort = "title",
    desc: bool = False,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0, le=1_000_000),
    details: bool = Query(False, description="Add genres, topics, ISBNs, places, readers…"),
) -> BrowsePage:
    """One page of works for the library view, filtered and sorted on the server.

    ``sort=list`` orders by the position on the (first) list given in ``list``.
    """
    group = _filter_from_query(
        filter,
        q,
        [str(f) for f in format],
        audience,
        series_id,
        creator_id,
        room_id,
        shelf_id,
        list,
        unplaced,
    )
    total, cards = svc.browse(
        ctx,
        library_id,
        group,
        sort=sort,
        descending=desc,
        list_id=list[0] if list else None,
        limit=limit,
        offset=offset,
    )
    items = [WorkCard.model_validate(c, from_attributes=True) for c in cards]
    if details:
        for item, row in zip(items, export.details(ctx, library_id, cards), strict=True):
            item.details = WorkDetails(
                genres=row.genres,
                subjects=row.subjects,
                isbns=row.isbns,
                publishers=row.publishers,
                languages=row.languages,
                pages=row.pages,
                locations=row.locations,
                read_by=row.read_by,
                last_read=row.last_read,
                rating=row.rating,
                community_rating=row.community_rating,
                community_rating_count=row.community_rating_count,
                added=row.card.created_at.date(),
            )
    return BrowsePage(total=total, offset=offset, items=items)


class Hit(_Out):
    id: uuid.UUID
    name: str
    detail: str | None


class SearchResult(_Out):
    works: list[WorkCard]
    work_total: int
    creators: list[Hit]
    series: list[Hit]
    shelves: list[Hit]
    lists: list[Hit]


class WorkIds(BaseModel):
    total: int
    ids: list[uuid.UUID]


@router.get("/browse/ids", response_model=WorkIds)
def browse_ids(library_id: uuid.UUID, ctx: CtxDep, f: WorkFilter) -> WorkIds:
    """Ids of all works matching the filter, for "select all" (at most what one bulk
    action takes)."""
    total, ids = svc.browse_ids(ctx, library_id, f.group, limit=bulk.MAX_WORKS)
    return WorkIds(total=total, ids=ids)


@router.get("/search", response_model=SearchResult)
def search(library_id: uuid.UUID, ctx: CtxDep, q: str = Query(min_length=1, max_length=300)) -> Any:
    """Quick search across works, authors, series, shelves and lists."""
    return SearchResult.model_validate(svc.global_search(ctx, library_id, q))


class FacetOut(_Out):
    value: str
    label: str
    count: int


@router.get("/facets", response_model=list[FacetOut])
def facets(
    library_id: uuid.UUID,
    ctx: CtxDep,
    field: svc.FacetField,
    q: str = Query("", max_length=300),
    value: list[str] | None = Query(None, max_length=200),
    limit: int = Query(30, ge=1, le=200),
) -> Any:
    """Values for a filter picker (authors, series, genres, topics, languages) with counts."""
    return [
        FacetOut.model_validate(f)
        for f in svc.facets(ctx, library_id, field, q, values=value, limit=limit)
    ]


class BulkResult(BaseModel):
    group_id: uuid.UUID
    changed: int


@router.post("/bulk", response_model=BulkResult)
def bulk_action(library_id: uuid.UUID, body: bulk.BulkRequest, ctx: CtxDep) -> BulkResult:
    """Apply one action to many works; undo it as one operation via history."""
    changed = bulk.run(ctx, library_id, body)
    return BulkResult(group_id=ctx.group_id, changed=changed)


ListOut = out_model(organize.LIST)


class ListWorks(BaseModel):
    add: Annotated[list[uuid.UUID], Field(max_length=bulk.MAX_WORKS)] = Field(
        default_factory=lambda: []
    )
    remove: Annotated[list[uuid.UUID], Field(max_length=bulk.MAX_WORKS)] = Field(
        default_factory=lambda: []
    )


@router.post("/lists/{list_id}/works", response_model=ListOut)
def list_works(library_id: uuid.UUID, list_id: uuid.UUID, body: ListWorks, ctx: CtxDep) -> Any:
    """Add works to the end of a list and/or remove them."""
    obj = organize.change_list_works(ctx, library_id, list_id, add=body.add, remove=body.remove)
    return to_out(ListOut, organize.LIST, ctx, obj)


@router.get("/works/{work_id}/detail", response_model=WorkDetail)
def work_detail(library_id: uuid.UUID, work_id: uuid.UUID, ctx: CtxDep) -> Any:
    """Everything the book detail page shows, in one request."""
    h = catalog.holding(ctx, library_id, work_id)
    creator_ids = {c.creator_id for c in h.work.contributors}
    for e in h.editions:
        creator_ids.update(c.creator_id for c in e.contributors)
    creators = [ctx.db.get(Creator, cid) for cid in creator_ids]
    series = ctx.db.get(Series, h.work.series_id) if h.work.series_id else None
    shelf_ids = {i.shelf_id for i in h.items if i.shelf_id is not None}
    return WorkDetail(
        work=to_out(WorkOut, catalog.WORK, ctx, h.work),
        series=to_out(SeriesOut, catalog.SERIES, ctx, series) if series else None,
        creators=[to_out(CreatorOut, catalog.CREATOR, ctx, c) for c in creators if c],
        editions=[to_out(EditionOut, catalog.EDITION, ctx, e) for e in h.editions],
        items=[to_out(ItemOut, catalog.ITEM, ctx, i) for i in h.items],
        shelves=[
            ShelfPathOut.model_validate(p) for p in svc.shelf_paths(ctx, library_id, shelf_ids)
        ],
        lists=[
            ListRef(id=x.id, name=x.name, personal=x.owner_user_id is not None)
            for x in organize.lists_of_work(ctx, library_id, work_id)
        ],
        readings=[
            to_out(ReadingOut, reading.READING, ctx, r)
            for r in reading.readings(ctx, library_id, work_id=work_id)
        ],
        loans=[
            to_out(LoanOut, reading.LOAN, ctx, x.loan)
            for x in reading.loans(ctx, library_id, state="all", item_ids=[i.id for i in h.items])
        ],
        notes=[
            to_out(NoteOut, notes.NOTE, ctx, n)
            for n in notes.list_notes(ctx, library_id, work_id=work_id, limit=500).notes
        ],
        files=[
            to_out(FileOut, files.FILE, ctx, f)
            for f in files.files_of_work(ctx, library_id, work_id)
        ],
        positions=[
            FilePosition.model_validate(p)
            for p in reader.positions_of_work(ctx, library_id, work_id)
        ],
    )


PersonOut = out_model(libraries.PERSON)
WishOut = out_model(catalog.WISH)


class WishView(BaseModel):
    wish: WishOut  # type: ignore[valid-type]
    work: WorkCard


@router.get("/wishes/overview", response_model=list[WishView])
def wishes_overview(library_id: uuid.UUID, ctx: CtxDep) -> Any:
    """Live wishes with a card of the wished work, highest priority first."""
    return [
        WishView(
            wish=to_out(WishOut, catalog.WISH, ctx, wish),
            work=WorkCard.model_validate(card, from_attributes=True),
        )
        for wish, card in svc.wishes(ctx, library_id)
    ]


@router.get("/people/me", response_model=PersonOut | None)
def my_person(library_id: uuid.UUID, ctx: CtxDep) -> Any:
    """The signed-in user's own person in this library (for wishes and readings)."""
    person = libraries.my_person(ctx, library_id)
    return to_out(PersonOut, libraries.PERSON, ctx, person) if person else None


@router.get("/creators/lookup", response_model=CreatorOut | None)
def creator_lookup(
    library_id: uuid.UUID, ctx: CtxDep, name: str = Query(min_length=1, max_length=300)
) -> Any:
    """Find a creator by name, ignoring case and diacritics."""
    ctx.require(library_id, Role.viewer)
    creator = catalog.find_creator_by_name(ctx, library_id, name)
    return to_out(CreatorOut, catalog.CREATOR, ctx, creator) if creator else None


@router.get("/locations", response_model=LocationTree)
def locations(library_id: uuid.UUID, ctx: CtxDep) -> Any:
    """Rooms → bookcases → shelves with the number of copies on each shelf."""
    return LocationTree.model_validate(svc.location_tree(ctx, library_id))
