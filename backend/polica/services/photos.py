"""Shelf photos: upload, straighten, shelf strips, the bookcase view and the queue
of photos waiting for Claude. Also where a copy's spine is on a photo."""

import io
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Annotated, Any, Literal

from PIL import Image
from pydantic import Field, model_validator
from sqlalchemy import select

from polica.config import Settings
from polica.media import enhance, open_image, store_image, store_processed, straighten
from polica.models import (
    Bookcase,
    ChangeSet,
    Edition,
    EditionWork,
    Item,
    Media,
    Room,
    Shelf,
    ShelfPhoto,
    Work,
)
from polica.services import catalog, entities
from polica.services.browse import cards
from polica.services.catalog import Fraction, Text, _In, strip
from polica.services.context import Ctx, Role
from polica.services.entities import EntitySpec, Reference
from polica.services.errors import InvalidInput, NotFound

PhotoStatus = Literal["none", "queued", "done", "problem"]


# ---------------------------------------------------------------- schemas


class ShelfPhotoUpdate(_In):
    shelf_id: uuid.UUID | None = None
    media_id: uuid.UUID | None = None
    corners: (
        Annotated[list[tuple[Fraction, Fraction]], Field(min_length=4, max_length=4)] | None
    ) = None
    enhanced: bool | None = None
    shelf_bounds: dict[uuid.UUID, tuple[Fraction, Fraction]] | None = None
    status: PhotoStatus | None = None
    status_note: Text | None = None
    change_set_id: uuid.UUID | None = None
    note: Text | None = None

    @model_validator(mode="after")
    def _bounds_order(self) -> "ShelfPhotoUpdate":
        for top, bottom in (self.shelf_bounds or {}).values():
            if bottom - top < 0.01:
                raise ValueError("a shelf strip must have its top above its bottom")
        return self


class ShelfPhotoCreate(ShelfPhotoUpdate):
    bookcase_id: uuid.UUID
    original_id: uuid.UUID
    media_id: uuid.UUID
    status: PhotoStatus = "queued"


def _check_media(ctx: Ctx, library_id: uuid.UUID, media_id: Any, name: str) -> None:
    media = ctx.db.get(Media, media_id)
    if media is None or media.library_id != library_id or media.kind != "shelf":
        raise InvalidInput("referenced record not found", field=name, entity="media")


def _validate(ctx: Ctx, library_id: uuid.UUID, data: dict[str, Any], obj: Any) -> None:
    for name in ("original_id", "media_id"):
        if data.get(name) is not None:
            _check_media(ctx, library_id, data[name], name)
    if "corners" in data and "media_id" not in data:
        raise InvalidInput("corners change only together with the photo", field="corners")
    if data.get("corners") is not None:
        data["corners"] = [list(c) for c in data["corners"]]
    bookcase_id = data.get("bookcase_id") or (obj.bookcase_id if obj else None)
    shelf_ids = set(
        ctx.db.scalars(
            select(Shelf.id).where(Shelf.bookcase_id == bookcase_id, Shelf.deleted_at.is_(None))
        )
    )
    if data.get("shelf_id") is not None and data["shelf_id"] not in shelf_ids:
        raise InvalidInput("the shelf is not in this bookcase", field="shelf_id")
    if "shelf_bounds" in data and data["shelf_bounds"] is None:
        data["shelf_bounds"] = {}  # no shelves marked yet
    if data.get("shelf_bounds"):
        bounds = data["shelf_bounds"]
        if set(bounds) - shelf_ids:
            raise InvalidInput("the shelf is not in this bookcase", field="shelf_bounds")
        data["shelf_bounds"] = {str(k): [float(t), float(b)] for k, (t, b) in bounds.items()}
    if data.get("change_set_id") is not None:
        cs = ctx.db.get(ChangeSet, data["change_set_id"])
        if cs is None or cs.library_id != library_id:
            raise InvalidInput(
                "referenced record not found", field="change_set_id", entity="change_set"
            )


SHELF_PHOTO = entities.register(
    EntitySpec(
        "shelf_photo",
        ShelfPhoto,
        ShelfPhotoCreate,
        ShelfPhotoUpdate,
        references={"bookcase_id": Reference("bookcase"), "shelf_id": Reference("shelf")},
        validate=_validate,
    )
)


# ---------------------------------------------------------------- writing


def upload(
    ctx: Ctx,
    settings: Settings,
    library_id: uuid.UUID,
    *,
    bookcase_id: uuid.UUID,
    shelf_id: uuid.UUID | None,
    queue: bool,
    data: bytes,
) -> ShelfPhoto:
    ctx.require(library_id, Role.editor)
    entities.load(ctx, catalog.BOOKCASE, library_id, bookcase_id)  # 404 before storing
    media = store_image(ctx.db, settings, library_id=library_id, kind="shelf", data=data)
    photo: ShelfPhoto = entities.create(
        ctx,
        SHELF_PHOTO,
        library_id,
        {
            "bookcase_id": bookcase_id,
            "shelf_id": shelf_id,
            "original_id": media.id,
            "media_id": media.id,
            "status": "queued" if queue else "none",
        },
    )
    return photo


def straighten_photo(
    ctx: Ctx,
    settings: Settings,
    library_id: uuid.UUID,
    photo_id: uuid.UUID,
    *,
    corners: list[tuple[float, float]] | None,
    enhanced: bool,
    version: int,
) -> ShelfPhoto:
    """Cut the bookcase out of the original along ``corners`` (None = whole photo)."""
    ctx.require(library_id, Role.editor)
    photo: ShelfPhoto = entities.load(ctx, SHELF_PHOTO, library_id, photo_id)
    original = ctx.db.get(Media, photo.original_id)
    if original is None:
        raise NotFound("photo file missing")
    if corners is None and not enhanced:
        media_id = original.id
    else:
        img = open_image(settings, original)
        if corners is not None:
            img = straighten(img, corners)
        if enhanced:
            img = enhance(img)
        media_id = store_processed(
            ctx.db, settings, library_id=library_id, kind="shelf", img=img
        ).id
    updated: ShelfPhoto = entities.update(
        ctx,
        SHELF_PHOTO,
        library_id,
        photo.id,
        {
            "media_id": media_id,
            "corners": [list(c) for c in corners] if corners else None,
            "enhanced": enhanced,
        },
        expected_version=version,
    )
    return updated


def set_status(
    ctx: Ctx,
    library_id: uuid.UUID,
    photo_id: uuid.UUID,
    status: PhotoStatus,
    note: str | None = None,
    change_set_id: uuid.UUID | None = None,
) -> ShelfPhoto:
    """Mark a queued photo as processed or as a problem (the one direct MCP write)."""
    ctx.require(library_id, Role.editor)
    data: dict[str, Any] = {"status": status, "status_note": note}
    if change_set_id is not None:
        data["change_set_id"] = change_set_id
    photo: ShelfPhoto = entities.update(
        ctx, SHELF_PHOTO, library_id, photo_id, data, expected_version=None
    )
    return photo


# ---------------------------------------------------------------- reading


@dataclass
class ShelfItem:
    item_id: uuid.UUID
    version: int
    work_id: uuid.UUID | None
    title: str
    authors: list[str]
    format: str | None
    isbn13: str | None
    page_count: int | None
    shelf_position: int | None
    spine_box: dict[str, Any] | None


def shelf_items(
    ctx: Ctx, library_id: uuid.UUID, shelf_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[ShelfItem]]:
    """Copies on the shelves in their order (left to right), with titles."""
    ctx.require(library_id, Role.viewer)
    out: dict[uuid.UUID, list[ShelfItem]] = defaultdict(list)
    if not shelf_ids:
        return out
    rows = list(
        ctx.db.execute(
            select(Item, Edition)
            .join(Edition, Edition.id == Item.edition_id)
            .where(
                Item.library_id == library_id,
                Item.shelf_id.in_(shelf_ids),
                Item.deleted_at.is_(None),
                Edition.deleted_at.is_(None),
            )
            .order_by(Item.shelf_position.asc().nulls_last(), Item.created_at, Item.id)
        ).all()
    )
    first_work: dict[uuid.UUID, uuid.UUID] = {}
    for edition_id, work_id in ctx.db.execute(
        select(EditionWork.edition_id, EditionWork.work_id)
        .where(EditionWork.edition_id.in_({e.id for _, e in rows}))
        .order_by(EditionWork.edition_id, EditionWork.position)
    ).all():
        first_work.setdefault(edition_id, work_id)
    works = {
        w.id: w for w in ctx.db.scalars(select(Work).where(Work.id.in_(set(first_work.values()))))
    }
    by_work = {c.id: c for c in cards(ctx, list(works.values()))}
    for item, edition in rows:
        first = first_work.get(edition.id)
        card = by_work.get(first) if first else None
        assert item.shelf_id is not None
        out[item.shelf_id].append(
            ShelfItem(
                item_id=item.id,
                version=item.version,
                work_id=first,
                title=edition.title or (card.title if card else "") or "",
                authors=card.authors if card else [],
                format=edition.format,
                isbn13=edition.isbn13,
                page_count=edition.page_count,
                shelf_position=item.shelf_position,
                spine_box=item.spine_box,
            )
        )
    return out


@dataclass
class PhotoInfo:
    id: uuid.UUID
    version: int
    bookcase_id: uuid.UUID
    shelf_id: uuid.UUID | None
    original_id: uuid.UUID
    media_id: uuid.UUID
    width: int
    height: int
    corners: list[list[float]] | None
    enhanced: bool
    shelf_bounds: dict[str, list[float]]
    status: str
    status_note: str | None
    change_set_id: uuid.UUID | None
    note: str | None
    created_at: datetime


def photo_info(ctx: Ctx, photo: ShelfPhoto) -> PhotoInfo:
    media = ctx.db.get(Media, photo.media_id)
    return PhotoInfo(
        id=photo.id,
        version=photo.version,
        bookcase_id=photo.bookcase_id,
        shelf_id=photo.shelf_id,
        original_id=photo.original_id,
        media_id=photo.media_id,
        width=media.width if media else 0,
        height=media.height if media else 0,
        corners=photo.corners,
        enhanced=photo.enhanced,
        shelf_bounds=photo.shelf_bounds or {},
        status=photo.status,
        status_note=photo.status_note,
        change_set_id=photo.change_set_id,
        note=photo.note,
        created_at=photo.created_at,
    )


def _alive_photos(library_id: uuid.UUID) -> Any:
    return select(ShelfPhoto).where(
        ShelfPhoto.library_id == library_id, ShelfPhoto.deleted_at.is_(None)
    )


@dataclass
class ShelfView:
    id: uuid.UUID
    name: str
    position: int
    version: int
    width_cm: float | None
    items: list[ShelfItem]


@dataclass
class BookcaseView:
    id: uuid.UUID
    name: str
    version: int
    note: str | None
    room_id: uuid.UUID
    room: str
    shelves: list[ShelfView]
    photos: list[PhotoInfo]
    # Shown on the map: the newest photo of the whole bookcase.
    display_photo_id: uuid.UUID | None = None
    other_bookcases: list[tuple[uuid.UUID, str]] = field(default_factory=list)


def bookcase_view(ctx: Ctx, library_id: uuid.UUID, bookcase_id: uuid.UUID) -> BookcaseView:
    ctx.require(library_id, Role.viewer)
    bookcase: Bookcase = entities.load(ctx, catalog.BOOKCASE, library_id, bookcase_id)
    room = ctx.db.get(Room, bookcase.room_id)
    shelves = list(
        ctx.db.scalars(
            select(Shelf)
            .where(Shelf.bookcase_id == bookcase.id, Shelf.deleted_at.is_(None))
            .order_by(Shelf.position, Shelf.name)
        )
    )
    items = shelf_items(ctx, library_id, [s.id for s in shelves])
    photos = [
        photo_info(ctx, p)
        for p in ctx.db.scalars(
            _alive_photos(library_id)
            .where(ShelfPhoto.bookcase_id == bookcase.id)
            .order_by(ShelfPhoto.created_at.desc(), ShelfPhoto.id.desc())
        )
    ]
    display = next((p.id for p in photos if p.shelf_id is None), None)
    return BookcaseView(
        id=bookcase.id,
        name=bookcase.name,
        version=bookcase.version,
        note=bookcase.note,
        room_id=bookcase.room_id,
        room=room.name if room else "",
        shelves=[
            ShelfView(s.id, s.name, s.position, s.version, s.width_cm, items.get(s.id, []))
            for s in shelves
        ],
        photos=photos,
        display_photo_id=display,
    )


@dataclass
class QueuedPhoto:
    photo: PhotoInfo
    room: str
    bookcase: str
    shelf: str | None
    shelves: list[tuple[uuid.UUID, str]]


def list_photos(
    ctx: Ctx, library_id: uuid.UUID, status: str | None = "queued", limit: int = 50
) -> list[QueuedPhoto]:
    ctx.require(library_id, Role.viewer)
    stmt = _alive_photos(library_id).order_by(ShelfPhoto.created_at, ShelfPhoto.id)
    if status:
        stmt = stmt.where(ShelfPhoto.status == status)
    photos = list(ctx.db.scalars(stmt.limit(max(1, min(limit, 200)))))
    out: list[QueuedPhoto] = []
    for p in photos:
        bookcase = ctx.db.get(Bookcase, p.bookcase_id)
        room = ctx.db.get(Room, bookcase.room_id) if bookcase else None
        rows = ctx.db.execute(
            select(Shelf.id, Shelf.name)
            .where(Shelf.bookcase_id == p.bookcase_id, Shelf.deleted_at.is_(None))
            .order_by(Shelf.position, Shelf.name)
        ).all()
        shelves = [(row[0], row[1]) for row in rows]
        shelf = next((n for i, n in shelves if i == p.shelf_id), None)
        out.append(
            QueuedPhoto(
                photo=photo_info(ctx, p),
                room=room.name if room else "",
                bookcase=bookcase.name if bookcase else "",
                shelf=shelf,
                shelves=shelves,
            )
        )
    return out


def photo_image(
    ctx: Ctx,
    settings: Settings,
    library_id: uuid.UUID,
    photo_id: uuid.UUID,
    shelf_id: uuid.UUID | None = None,
    max_side: int = 1568,
) -> tuple[bytes, tuple[float, float]]:
    """JPEG of the (straightened) photo or of one shelf's strip, sized for Claude.
    Returns the image and the part of the photo it shows (top, bottom)."""
    ctx.require(library_id, Role.viewer)
    photo: ShelfPhoto = entities.load(ctx, SHELF_PHOTO, library_id, photo_id)
    media = ctx.db.get(Media, photo.media_id)
    if media is None:
        raise NotFound("photo file missing")
    img = open_image(settings, media)
    part = (0.0, 1.0)
    if shelf_id is not None:
        found = strip(photo, shelf_id)
        if found is None:
            raise InvalidInput("the photo has no strip for this shelf", field="shelf_id")
        part = found
        img = img.crop((0, round(part[0] * img.height), img.width, round(part[1] * img.height)))
    img.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    img.save(out, "JPEG", quality=88)
    return out.getvalue(), part


def _bookcase_dependants(ctx: Ctx, obj: Bookcase) -> list[tuple[EntitySpec, Any]]:
    photos = ctx.db.scalars(
        select(ShelfPhoto).where(ShelfPhoto.bookcase_id == obj.id, ShelfPhoto.deleted_at.is_(None))
    )
    return [(SHELF_PHOTO, p) for p in photos]


# A bookcase's photos go to the trash with it (photos are defined after the catalogue).
catalog.BOOKCASE.dependants = _bookcase_dependants
