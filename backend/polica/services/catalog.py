"""Catalog: creators, series, works, editions, items, wishes and locations."""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from sqlalchemy import select

from polica import isbn as isbnlib
from polica.genres import Genre
from polica.models import (
    Bookcase,
    Creator,
    Edition,
    EditionContributor,
    EditionWork,
    Item,
    Media,
    Room,
    Series,
    Shelf,
    ShelfPhoto,
    Wish,
    Work,
    WorkContributor,
    WorkGenre,
    WorkSubject,
)
from polica.services import entities
from polica.services.context import Ctx, Role
from polica.services.entities import EntitySpec, Reference, count_where
from polica.services.errors import InvalidInput
from polica.text import fold

Str200 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Str300 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
Str500 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Text = Annotated[str, StringConstraints(max_length=20000)]
Lang = Annotated[str, StringConstraints(pattern=r"^[a-z]{2,3}(-[A-Za-z]{2,4})?$")]
Year = Annotated[int, Field(ge=-3000, le=2100)]
Link = Annotated[str, StringConstraints(pattern=r"^https?://\S+$", max_length=1000)]
Subject = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
ExternalIds = dict[
    Annotated[str, StringConstraints(max_length=50)],
    Annotated[str, StringConstraints(max_length=300)],
]

WorkRole = Literal["author", "illustrator", "editor", "translator", "foreword", "adapter"]
EditionRole = Literal["translator", "narrator", "illustrator", "editor"]
Audience = Literal["children", "youth", "adult"]
Format = Literal["print_book", "ebook", "audiobook", "magazine", "comic", "other_print"]
ItemKind = Literal["physical", "digital"]
Ownership = Literal["owned", "borrowed", "library_loan", "given_away", "sold", "lost"]
Condition = Literal["new", "very_good", "good", "fair", "poor"]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ContributorIn(_In):
    creator_id: uuid.UUID
    role: WorkRole = "author"


class EditionContributorIn(_In):
    creator_id: uuid.UUID
    role: EditionRole


# ---------------------------------------------------------------- creators


class CreatorCreate(_In):
    name: Str300
    sort_name: Str300 | None = None
    note: Text | None = None
    external_ids: ExternalIds = Field(default_factory=dict)


class CreatorUpdate(_In):
    name: Str300 | None = None
    sort_name: Str300 | None = None
    note: Text | None = None
    external_ids: ExternalIds | None = None


def _creator_in_use(ctx: Ctx, obj: Creator) -> list[tuple[str, int]]:
    works = count_where(
        ctx.db,
        Work,
        Work.id.in_(select(WorkContributor.work_id).where(WorkContributor.creator_id == obj.id)),
    )
    editions = count_where(
        ctx.db,
        Edition,
        Edition.id.in_(
            select(EditionContributor.edition_id).where(EditionContributor.creator_id == obj.id)
        ),
    )
    return [("work", works), ("edition", editions)]


CREATOR = entities.register(
    EntitySpec("creator", Creator, CreatorCreate, CreatorUpdate, in_use=_creator_in_use)
)


# ---------------------------------------------------------------- series


class SeriesCreate(_In):
    name: Str300
    description: Text | None = None
    total_parts: Annotated[int, Field(ge=1, le=10000)] | None = None


class SeriesUpdate(_In):
    name: Str300 | None = None
    description: Text | None = None
    total_parts: Annotated[int, Field(ge=1, le=10000)] | None = None


SERIES = entities.register(
    EntitySpec(
        "series",
        Series,
        SeriesCreate,
        SeriesUpdate,
        in_use=lambda ctx, obj: [("work", count_where(ctx.db, Work, Work.series_id == obj.id))],
    )
)


# ---------------------------------------------------------------- works


class WorkCreate(_In):
    title: Str500
    subtitle: Str500 | None = None
    original_title: Str500 | None = None
    original_language: Lang | None = None
    first_published_year: Year | None = None
    description: Text | None = None
    audience: Audience | None = None
    series_id: uuid.UUID | None = None
    series_position: Annotated[float, Field(ge=0, le=100000)] | None = None
    external_links: Annotated[list[Link], Field(max_length=20)] = Field(default_factory=list)
    external_ids: ExternalIds = Field(default_factory=dict)
    contributors: Annotated[list[ContributorIn], Field(max_length=50)] = Field(default_factory=list)
    genres: Annotated[list[Genre], Field(max_length=10)] = Field(default_factory=list)
    # free-text topics, for what the fixed list of genres does not cover
    subjects: Annotated[list[Subject], Field(max_length=50)] = Field(default_factory=list)


class WorkUpdate(_In):
    title: Str500 | None = None
    subtitle: Str500 | None = None
    original_title: Str500 | None = None
    original_language: Lang | None = None
    first_published_year: Year | None = None
    description: Text | None = None
    audience: Audience | None = None
    series_id: uuid.UUID | None = None
    series_position: Annotated[float, Field(ge=0, le=100000)] | None = None
    external_links: Annotated[list[Link], Field(max_length=20)] | None = None
    external_ids: ExternalIds | None = None
    contributors: Annotated[list[ContributorIn], Field(max_length=50)] | None = None
    genres: Annotated[list[Genre], Field(max_length=10)] | None = None
    subjects: Annotated[list[Subject], Field(max_length=50)] | None = None


def _work_snapshot(ctx: Ctx, obj: Work) -> dict[str, Any]:
    return {
        "contributors": [{"creator_id": c.creator_id, "role": c.role} for c in obj.contributors],
        "genres": sorted(g.genre for g in obj.genres),
        "subjects": sorted(s.name for s in obj.subjects),
    }


def _work_apply(ctx: Ctx, obj: Work, data: dict[str, Any]) -> None:
    if "contributors" in data:
        seen: set[tuple[Any, str]] = set()
        rows = []
        for i, c in enumerate(data["contributors"] or []):
            key = (c["creator_id"], c["role"])
            if key in seen:
                continue
            seen.add(key)
            rows.append(WorkContributor(creator_id=c["creator_id"], role=c["role"], position=i))
        obj.contributors = rows
    if "genres" in data:
        obj.genres = [WorkGenre(genre=g) for g in sorted(set(data["genres"] or []))]
    if "subjects" in data:
        names = {fold(s): s for s in data["subjects"] or []}
        obj.subjects = [WorkSubject(name=n) for n in sorted(names.values())]


def _work_dependants(ctx: Ctx, obj: Work) -> list[tuple[EntitySpec, Any]]:
    deps: list[tuple[EntitySpec, Any]] = []
    edition_ids = ctx.db.scalars(
        select(EditionWork.edition_id).where(EditionWork.work_id == obj.id)
    )
    for edition in ctx.db.scalars(
        select(Edition).where(Edition.id.in_(list(edition_ids)), Edition.deleted_at.is_(None))
    ):
        others = [ew for ew in edition.works if ew.work_id != obj.id]
        alive = [
            ew for ew in others if (w := ctx.db.get(Work, ew.work_id)) and w.deleted_at is None
        ]
        if not alive:
            deps.append((EDITION, edition))
    for wish in ctx.db.scalars(
        select(Wish).where(Wish.work_id == obj.id, Wish.deleted_at.is_(None))
    ):
        deps.append((WISH, wish))
    return deps


def _contributor_refs(data: dict[str, Any]) -> Iterable[tuple[str, Any]]:
    for c in data.get("contributors") or []:
        yield "creator", c["creator_id"]


WORK = entities.register(
    EntitySpec(
        "work",
        Work,
        WorkCreate,
        WorkUpdate,
        references={"series_id": Reference("series")},
        nested_snapshot=_work_snapshot,
        nested_apply=_work_apply,
        nested_references=_contributor_refs,
        dependants=_work_dependants,
    )
)


# ---------------------------------------------------------------- editions


def _isbn13(v: str | None) -> str | None:
    if v is None:
        return None
    norm = isbnlib.normalize(v)
    if norm is None:
        raise ValueError("invalid ISBN")
    return norm[0]


def _isbn10(v: str | None) -> str | None:
    if v is None:
        return None
    cleaned = isbnlib.clean(v)
    if not isbnlib.is_valid_isbn10(cleaned):
        raise ValueError("invalid ISBN-10")
    return cleaned


class _EditionFields(_In):
    title: Str500 | None = None
    subtitle: Str500 | None = None
    isbn13: str | None = None
    isbn10: str | None = None
    identifiers: ExternalIds | None = None
    publisher: Str300 | None = None
    published_year: Year | None = None
    language: Lang | None = None
    page_count: Annotated[int, Field(ge=1, le=100000)] | None = None
    duration_seconds: Annotated[int, Field(ge=1, le=10_000_000)] | None = None
    binding: Annotated[str, StringConstraints(max_length=50)] | None = None
    dimensions: Annotated[str, StringConstraints(max_length=100)] | None = None
    edition_statement: Str200 | None = None
    description: Text | None = None
    cover_id: uuid.UUID | None = None
    metadata_source: Annotated[str, StringConstraints(max_length=100)] | None = None
    community_rating: Annotated[float, Field(ge=0, le=5)] | None = None
    community_rating_count: Annotated[int, Field(ge=0, le=100_000_000)] | None = None
    community_rating_source: Annotated[str, StringConstraints(max_length=50)] | None = None
    toc_text: Annotated[str, StringConstraints(max_length=100_000)] | None = None
    toc_url: Link | None = None
    contributors: Annotated[list[EditionContributorIn], Field(max_length=50)] | None = None

    @field_validator("isbn13")
    @classmethod
    def _check_isbn13(cls, v: str | None) -> str | None:
        return _isbn13(v)

    @field_validator("isbn10")
    @classmethod
    def _check_isbn10(cls, v: str | None) -> str | None:
        return _isbn10(v)


class EditionCreate(_EditionFields):
    format: Format
    work_ids: Annotated[list[uuid.UUID], Field(min_length=1, max_length=100)]


class EditionUpdate(_EditionFields):
    format: Format | None = None
    work_ids: Annotated[list[uuid.UUID], Field(min_length=1, max_length=100)] | None = None


def _edition_snapshot(ctx: Ctx, obj: Edition) -> dict[str, Any]:
    return {
        "work_ids": [ew.work_id for ew in obj.works],
        "contributors": [{"creator_id": c.creator_id, "role": c.role} for c in obj.contributors],
    }


def _edition_apply(ctx: Ctx, obj: Edition, data: dict[str, Any]) -> None:
    if "work_ids" in data:
        ids = list(dict.fromkeys(data["work_ids"]))
        obj.works = [EditionWork(work_id=w, position=i) for i, w in enumerate(ids)]
    if "contributors" in data:
        seen: set[tuple[Any, str]] = set()
        rows = []
        for i, c in enumerate(data["contributors"] or []):
            key = (c["creator_id"], c["role"])
            if key not in seen:
                seen.add(key)
                rows.append(
                    EditionContributor(creator_id=c["creator_id"], role=c["role"], position=i)
                )
        obj.contributors = rows


def _edition_validate(ctx: Ctx, library_id: uuid.UUID, data: dict[str, Any], obj: Any) -> None:
    cover_id = data.get("cover_id")
    if cover_id is not None:
        media = ctx.db.get(Media, cover_id)
        if media is None or media.library_id != library_id:
            raise InvalidInput("referenced record not found", field="cover_id", entity="media")
    if data.get("isbn13") and not data.get("isbn10"):
        data["isbn10"] = isbnlib.to_isbn10(data["isbn13"])


def _edition_dependants(ctx: Ctx, obj: Edition) -> list[tuple[EntitySpec, Any]]:
    items = ctx.db.scalars(select(Item).where(Item.edition_id == obj.id, Item.deleted_at.is_(None)))
    return [(ITEM, i) for i in items]


EDITION = entities.register(
    EntitySpec(
        "edition",
        Edition,
        EditionCreate,
        EditionUpdate,
        references={"work_ids": Reference("work", many=True)},
        nested_snapshot=_edition_snapshot,
        nested_apply=_edition_apply,
        nested_references=_contributor_refs,
        validate=_edition_validate,
        dependants=_edition_dependants,
    )
)


# ---------------------------------------------------------------- locations


class RoomCreate(_In):
    name: Str200
    position: Annotated[int, Field(ge=0, le=100000)] = 0
    note: Text | None = None


class RoomUpdate(_In):
    name: Str200 | None = None
    position: Annotated[int, Field(ge=0, le=100000)] | None = None
    note: Text | None = None


class BookcaseCreate(RoomCreate):
    room_id: uuid.UUID


class BookcaseUpdate(RoomUpdate):
    room_id: uuid.UUID | None = None


class ShelfCreate(_In):
    bookcase_id: uuid.UUID
    name: Str200
    position: Annotated[int, Field(ge=0, le=1000)] = 0
    width_cm: Annotated[float, Field(gt=0, le=10000)] | None = None


class ShelfUpdate(_In):
    bookcase_id: uuid.UUID | None = None
    name: Str200 | None = None
    position: Annotated[int, Field(ge=0, le=1000)] | None = None
    width_cm: Annotated[float, Field(gt=0, le=10000)] | None = None


ROOM = entities.register(
    EntitySpec(
        "room",
        Room,
        RoomCreate,
        RoomUpdate,
        in_use=lambda ctx, o: [
            ("bookcase", count_where(ctx.db, Bookcase, Bookcase.room_id == o.id))
        ],
    )
)
BOOKCASE = entities.register(
    EntitySpec(
        "bookcase",
        Bookcase,
        BookcaseCreate,
        BookcaseUpdate,
        references={"room_id": Reference("room")},
        in_use=lambda ctx, o: [("shelf", count_where(ctx.db, Shelf, Shelf.bookcase_id == o.id))],
    )
)
SHELF = entities.register(
    EntitySpec(
        "shelf",
        Shelf,
        ShelfCreate,
        ShelfUpdate,
        references={"bookcase_id": Reference("bookcase")},
        in_use=lambda ctx, o: [("item", count_where(ctx.db, Item, Item.shelf_id == o.id))],
    )
)


# ---------------------------------------------------------------- items


Money = Annotated[Decimal, Field(ge=0, le=Decimal("9999999999.99"), decimal_places=2)]
Fraction = Annotated[float, Field(ge=0, le=1)]
STRIP_MARGIN = 0.02  # a shelf strip for Claude includes a bit above and below


# ---------------------------------------------------------------- spine boxes


class SpineBox(_In):
    """Where a copy's spine is on a shelf photo, as fractions of the photo.

    With ``shelf_id`` the numbers are relative to that shelf's strip as
    ``get_shelf_photo`` returns it; they are converted to the whole photo."""

    photo_id: uuid.UUID
    x: Fraction
    y: Fraction
    w: Annotated[float, Field(gt=0, le=1)]
    h: Annotated[float, Field(gt=0, le=1)]
    shelf_id: uuid.UUID | None = None


def strip(photo: ShelfPhoto, shelf_id: uuid.UUID) -> tuple[float, float] | None:
    """The part of the photo (top, bottom) shown for one shelf."""
    bounds = (photo.shelf_bounds or {}).get(str(shelf_id))
    if not bounds:
        return None
    top, bottom = bounds
    return max(0.0, top - STRIP_MARGIN), min(1.0, bottom + STRIP_MARGIN)


def clean_spine_box(ctx: Ctx, library_id: uuid.UUID, box: dict[str, Any]) -> dict[str, Any]:
    photo = ctx.db.get(ShelfPhoto, box["photo_id"])
    if photo is None or photo.library_id != library_id or photo.deleted_at is not None:
        raise InvalidInput("referenced record not found", field="spine_box", entity="shelf_photo")
    x, y, w, h = box["x"], box["y"], box["w"], box["h"]
    if box.get("shelf_id") is not None:
        part = strip(photo, box["shelf_id"])
        if part is None:
            raise InvalidInput("the photo has no strip for this shelf", field="spine_box")
        top, bottom = part
        y, h = top + y * (bottom - top), h * (bottom - top)
    w, h = min(w, 1 - x), min(h, 1 - y)
    return {
        "photo_id": str(photo.id),
        "x": round(x, 4),
        "y": round(y, 4),
        "w": round(max(w, 0.001), 4),
        "h": round(max(h, 0.001), 4),
    }


def _item_validate(ctx: Ctx, library_id: uuid.UUID, data: dict[str, Any], obj: Any) -> None:
    if data.get("spine_box") is not None:
        data["spine_box"] = clean_spine_box(ctx, library_id, data["spine_box"])


class _ItemFields(_In):
    ownership: Ownership | None = None
    shelf_id: uuid.UUID | None = None
    shelf_position: Annotated[int, Field(ge=0, le=100000)] | None = None
    condition: Condition | None = None
    signed: bool | None = None
    first_edition: bool | None = None
    inscription: Text | None = None
    inscription_from: Str200 | None = None
    acquired_on: date | None = None
    acquired_from: Str300 | None = None
    gift_from_person_id: uuid.UUID | None = None
    price: Money | None = None
    estimated_value: Money | None = None
    currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")] | None = None
    note: Text | None = None
    spine_box: SpineBox | None = None


class ItemCreate(_ItemFields):
    edition_id: uuid.UUID
    kind: ItemKind = "physical"


class ItemUpdate(_ItemFields):
    edition_id: uuid.UUID | None = None
    kind: ItemKind | None = None


_ITEM_REFS = {
    "edition_id": Reference("edition"),
    "shelf_id": Reference("shelf"),
    "gift_from_person_id": Reference("person"),
}

ITEM = entities.register(
    EntitySpec("item", Item, ItemCreate, ItemUpdate, references=_ITEM_REFS, validate=_item_validate)
)


# ---------------------------------------------------------------- wishes


class WishCreate(_In):
    person_id: uuid.UUID
    work_id: uuid.UUID
    edition_id: uuid.UUID | None = None
    kind: Literal["read", "buy"]
    priority: Annotated[int, Field(ge=0, le=3)] = 0
    note: Text | None = None


class WishUpdate(_In):
    person_id: uuid.UUID | None = None
    work_id: uuid.UUID | None = None
    edition_id: uuid.UUID | None = None
    kind: Literal["read", "buy"] | None = None
    priority: Annotated[int, Field(ge=0, le=3)] | None = None
    note: Text | None = None


WISH = entities.register(
    EntitySpec(
        "wish",
        Wish,
        WishCreate,
        WishUpdate,
        references={
            "person_id": Reference("person"),
            "work_id": Reference("work"),
            "edition_id": Reference("edition"),
        },
    )
)


# ---------------------------------------------------------------- queries


@dataclass
class Holding:
    """What the library has for one work: used by "Do we have it?"."""

    work: Work
    editions: list[Edition] = field(default_factory=list)
    items: list[Item] = field(default_factory=list)


def find_by_isbn(ctx: Ctx, library_id: uuid.UUID, raw_isbn: str) -> list[Holding]:
    ctx.require(library_id, Role.viewer)
    norm = isbnlib.normalize(raw_isbn)
    if norm is None:
        raise InvalidInput("invalid ISBN", field="isbn", code="invalid_isbn")
    editions = ctx.db.scalars(
        select(Edition).where(
            Edition.library_id == library_id,
            Edition.isbn13 == norm[0],
            Edition.deleted_at.is_(None),
        )
    )
    work_ids: list[uuid.UUID] = []
    for e in editions:
        work_ids.extend(ew.work_id for ew in e.works if ew.work_id not in work_ids)
    return [holding(ctx, library_id, wid) for wid in work_ids]


def holding(ctx: Ctx, library_id: uuid.UUID, work_id: uuid.UUID) -> Holding:
    work = entities.load(ctx, WORK, library_id, work_id)
    editions = list(
        ctx.db.scalars(
            select(Edition)
            .join(EditionWork, EditionWork.edition_id == Edition.id)
            .where(EditionWork.work_id == work_id, Edition.deleted_at.is_(None))
            .order_by(Edition.created_at)
        )
    )
    items = (
        list(
            ctx.db.scalars(
                select(Item)
                .where(Item.edition_id.in_([e.id for e in editions]), Item.deleted_at.is_(None))
                .order_by(Item.created_at)
            )
        )
        if editions
        else []
    )
    return Holding(work=work, editions=editions, items=items)


def find_creator_by_name(ctx: Ctx, library_id: uuid.UUID, name: str) -> Creator | None:
    return ctx.db.scalar(
        select(Creator)
        .where(
            Creator.library_id == library_id,
            Creator.name_key == fold(name),
            Creator.deleted_at.is_(None),
        )
        .order_by(Creator.created_at)
        .limit(1)
    )


def possible_duplicates(
    ctx: Ctx,
    library_id: uuid.UUID,
    *,
    title: str,
    authors: list[str],
    isbn13: str | None = None,
) -> list[Work]:
    """Works that are probably the same as the one being added."""
    ctx.require(library_id, Role.viewer)
    found: dict[uuid.UUID, Work] = {}
    if isbn13:
        for h in find_by_isbn(ctx, library_id, isbn13):
            found[h.work.id] = h.work
    folded_authors = {fold(a) for a in authors}
    for work in ctx.db.scalars(
        select(Work).where(
            Work.library_id == library_id, Work.title_key == fold(title), Work.deleted_at.is_(None)
        )
    ):
        names = {
            fold(c.name)
            for wc in work.contributors
            if (c := ctx.db.get(Creator, wc.creator_id)) is not None
        }
        if not folded_authors or not names or folded_authors & names:
            found[work.id] = work
    return list(found.values())
