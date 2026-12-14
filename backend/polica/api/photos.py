"""Shelf photos: upload, straighten, the bookcase view and the photo queue.

Reading, editing (shelf strips, status), trash and undo use the generic
``/shelf-photos`` routes; this router is included before them."""

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, File, Form, Query, UploadFile
from pydantic import BaseModel, ConfigDict, Field

from polica.api.deps import CtxDep, State
from polica.media import MAX_UPLOAD_BYTES
from polica.services import photos as svc
from polica.services.catalog import Fraction
from polica.services.errors import InvalidInput

router = APIRouter(prefix="/libraries/{library_id}", tags=["photos"])


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PhotoOut(_Out):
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


class SpineBoxOut(_Out):
    photo_id: uuid.UUID
    x: float
    y: float
    w: float
    h: float


class ShelfItemOut(_Out):
    item_id: uuid.UUID
    version: int
    work_id: uuid.UUID | None
    title: str
    authors: list[str]
    format: str | None
    isbn13: str | None
    page_count: int | None
    shelf_position: int | None
    spine_box: SpineBoxOut | None


class ShelfViewOut(_Out):
    id: uuid.UUID
    name: str
    position: int
    version: int
    width_cm: float | None
    items: list[ShelfItemOut]


class BookcaseViewOut(_Out):
    id: uuid.UUID
    name: str
    version: int
    note: str | None
    room_id: uuid.UUID
    room: str
    shelves: list[ShelfViewOut]
    photos: list[PhotoOut]
    display_photo_id: uuid.UUID | None


class QueuedPhotoOut(_Out):
    photo: PhotoOut
    room: str
    bookcase: str
    shelf: str | None


class StraightenIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Corners of the bookcase on the original: top-left, top-right, bottom-right,
    # bottom-left as fractions of the photo; null keeps the whole photo.
    corners: Annotated[list[tuple[Fraction, Fraction]], Field(min_length=4, max_length=4)] | None
    enhanced: bool = False
    version: int


@router.get("/bookcases/{bookcase_id}/view", response_model=BookcaseViewOut)
def bookcase_view(library_id: uuid.UUID, bookcase_id: uuid.UUID, ctx: CtxDep) -> Any:
    return BookcaseViewOut.model_validate(svc.bookcase_view(ctx, library_id, bookcase_id))


@router.get("/shelf-photos/queue", response_model=list[QueuedPhotoOut])
def photo_queue(
    library_id: uuid.UUID,
    ctx: CtxDep,
    status: Annotated[str | None, Query(pattern="^(none|queued|done|problem)$")] = "queued",
) -> Any:
    return [QueuedPhotoOut.model_validate(p) for p in svc.list_photos(ctx, library_id, status)]


@router.post("/shelf-photos/upload", response_model=PhotoOut, status_code=201)
async def upload_photo(
    library_id: uuid.UUID,
    ctx: CtxDep,
    state: State,
    file: Annotated[UploadFile, File()],
    bookcase_id: Annotated[uuid.UUID, Form()],
    shelf_id: Annotated[uuid.UUID | None, Form()] = None,
    queue: Annotated[bool, Form()] = True,
) -> Any:
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise InvalidInput("image too large", code="image_too_large")
    photo = svc.upload(
        ctx,
        state.settings,
        library_id,
        bookcase_id=bookcase_id,
        shelf_id=shelf_id,
        queue=queue,
        data=data,
    )
    return PhotoOut.model_validate(svc.photo_info(ctx, photo))


@router.post("/shelf-photos/{photo_id}/straighten", response_model=PhotoOut)
def straighten_photo(
    library_id: uuid.UUID, photo_id: uuid.UUID, body: StraightenIn, ctx: CtxDep, state: State
) -> Any:
    photo = svc.straighten_photo(
        ctx,
        state.settings,
        library_id,
        photo_id,
        corners=[tuple(c) for c in body.corners] if body.corners else None,  # type: ignore[misc]
        enhanced=body.enhanced,
        version=body.version,
    )
    return PhotoOut.model_validate(svc.photo_info(ctx, photo))
