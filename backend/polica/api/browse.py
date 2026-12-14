"""Browsing: work cards with filters, work detail and the location tree."""

import uuid
from typing import Any

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict

from polica.api.deps import CtxDep
from polica.api.entities import out_model, to_out
from polica.models import Creator, Series
from polica.services import browse as svc
from polica.services import catalog, libraries
from polica.services.catalog import Audience, Format
from polica.services.context import Role

router = APIRouter(prefix="/libraries/{library_id}", tags=["browse"])

WorkOut = out_model(catalog.WORK)
EditionOut = out_model(catalog.EDITION)
ItemOut = out_model(catalog.ITEM)
CreatorOut = out_model(catalog.CREATOR)
SeriesOut = out_model(catalog.SERIES)


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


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


class WorkDetail(BaseModel):
    work: WorkOut  # type: ignore[valid-type]
    series: SeriesOut | None  # type: ignore[valid-type]
    creators: list[CreatorOut]  # type: ignore[valid-type]
    editions: list[EditionOut]  # type: ignore[valid-type]
    items: list[ItemOut]  # type: ignore[valid-type]
    shelves: list[ShelfPathOut]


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


@router.get("/browse", response_model=BrowsePage)
def browse(
    library_id: uuid.UUID,
    ctx: CtxDep,
    q: str | None = Query(None, max_length=300),
    format: list[Format] = Query(default_factory=list),
    audience: Audience | None = None,
    series_id: uuid.UUID | None = None,
    creator_id: uuid.UUID | None = None,
    room_id: uuid.UUID | None = None,
    shelf_id: uuid.UUID | None = None,
    unplaced: bool = False,
    sort: svc.Sort = "title",
    desc: bool = False,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0, le=1_000_000),
) -> BrowsePage:
    """One page of works for the library view, filtered and sorted on the server."""
    filters = svc.Filters(
        q=q.strip() if q and q.strip() else None,
        formats=list(format),
        audience=audience,
        series_id=series_id,
        creator_id=creator_id,
        room_id=room_id,
        shelf_id=shelf_id,
        unplaced=unplaced,
    )
    total, cards = svc.browse(
        ctx, library_id, filters, sort=sort, descending=desc, limit=limit, offset=offset
    )
    return BrowsePage(
        total=total,
        offset=offset,
        items=[WorkCard.model_validate(c, from_attributes=True) for c in cards],
    )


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
