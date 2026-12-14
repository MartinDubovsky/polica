"""Book lookup and quick add, "do we have it?", media, history and undo."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, File, Form, Query, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from polica.api.deps import CtxDep, State
from polica.api.entities import out_model, to_out
from polica.media import MAX_UPLOAD_BYTES, media_path, store_image, thumbnail_webp
from polica.metadata.model import BookMetadata
from polica.models import Media
from polica.services import catalog, entities
from polica.services.books import AddBook, AddedBook, add_book
from polica.services.context import Ctx, Role
from polica.services.errors import InvalidInput, NotFound, ServiceError

_Fraction = Annotated[float, Field(ge=0, le=1)]
_CORNERS = TypeAdapter(
    Annotated[list[tuple[_Fraction, _Fraction]], Field(min_length=4, max_length=4)]
)

router = APIRouter(prefix="/libraries/{library_id}", tags=["catalog"])

WorkOut = out_model(catalog.WORK)
EditionOut = out_model(catalog.EDITION)
ItemOut = out_model(catalog.ITEM)


class HoldingOut(BaseModel):
    work: WorkOut  # type: ignore[valid-type]
    editions: list[EditionOut]  # type: ignore[valid-type]
    items: list[ItemOut]  # type: ignore[valid-type]


class MediaOut(BaseModel):
    id: uuid.UUID
    kind: str
    width: int
    height: int


class HistoryOut(BaseModel):
    id: uuid.UUID
    group_id: uuid.UUID
    at: datetime
    actor_user_id: uuid.UUID | None
    source: str
    action: str
    entity_type: str
    entity_id: uuid.UUID
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    revert_of: uuid.UUID | None
    reverted_by: uuid.UUID | None


class RevertOut(BaseModel):
    group_id: uuid.UUID


def _holding_out(ctx: Ctx, h: catalog.Holding) -> HoldingOut:
    return HoldingOut(
        work=to_out(WorkOut, catalog.WORK, ctx, h.work),
        editions=[to_out(EditionOut, catalog.EDITION, ctx, e) for e in h.editions],
        items=[to_out(ItemOut, catalog.ITEM, ctx, i) for i in h.items],
    )


@router.get("/metadata/isbn/{isbn}", response_model=BookMetadata | None)
def metadata_by_isbn(library_id: uuid.UUID, isbn: str, ctx: CtxDep, state: State) -> Any:
    """Look the ISBN up in external sources (Google Books, Open Library, Obálky knih)."""
    ctx.require(library_id, Role.editor)
    return state.metadata.by_isbn(isbn)


@router.get("/metadata/search", response_model=list[BookMetadata])
def metadata_search(
    library_id: uuid.UUID,
    ctx: CtxDep,
    state: State,
    q: str = Query(min_length=2, max_length=300),
    limit: int = Query(20, ge=1, le=40),
) -> Any:
    ctx.require(library_id, Role.editor)
    return state.metadata.search(q, limit)


@router.get(
    "/metadata/cover",
    response_class=Response,
    responses={200: {"content": {"image/webp": {}}}},
)
def metadata_cover(
    library_id: uuid.UUID,
    ctx: CtxDep,
    state: State,
    url: str = Query(max_length=1000),
) -> Response:
    """Preview of an external cover (allow-listed hosts only), re-encoded as WebP.

    The page's CSP allows images only from this server, so cover candidates from
    metadata sources are shown through here before one is chosen.
    """
    ctx.require(library_id, Role.editor)
    data = state.metadata.http.get_image(url)
    if not data:
        raise NotFound("cover not found")
    return Response(
        thumbnail_webp(data),
        media_type="image/webp",
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.get("/holdings/isbn/{isbn}", response_model=list[HoldingOut])
def holdings_by_isbn(library_id: uuid.UUID, isbn: str, ctx: CtxDep) -> Any:
    """Do we have it? Works with this ISBN, with all their editions and copies."""
    return [_holding_out(ctx, h) for h in catalog.find_by_isbn(ctx, library_id, isbn)]


@router.get("/works/{work_id}/holding", response_model=HoldingOut)
def work_holding(library_id: uuid.UUID, work_id: uuid.UUID, ctx: CtxDep) -> Any:
    return _holding_out(ctx, catalog.holding(ctx, library_id, work_id))


@router.get("/duplicates", response_model=list[WorkOut])  # type: ignore[valid-type]
def duplicates(
    library_id: uuid.UUID,
    ctx: CtxDep,
    title: str = Query(min_length=1, max_length=500),
    author: list[str] = Query(default_factory=list),
    isbn: str | None = None,
) -> Any:
    norm = None
    if isbn:
        from polica import isbn as isbnlib

        found = isbnlib.normalize(isbn)
        norm = found[0] if found else None
    works = catalog.possible_duplicates(ctx, library_id, title=title, authors=author, isbn13=norm)
    return [to_out(WorkOut, catalog.WORK, ctx, w) for w in works]


@router.post("/books", response_model=AddedBook, status_code=201)
def quick_add(library_id: uuid.UUID, body: AddBook, ctx: CtxDep, state: State) -> AddedBook:
    """Add a book in one step (work, authors, series, edition, cover, item)."""

    def fetch_cover(url: str) -> uuid.UUID | None:
        try:
            data = state.metadata.http.get_image(url)
            if not data:
                return None
            media = store_image(
                ctx.db,
                state.settings,
                library_id=library_id,
                kind="cover",
                data=data,
                source_url=url,
            )
            return media.id
        except ServiceError:
            return None  # a missing cover must not block adding the book

    return add_book(ctx, library_id, body, fetch_cover=fetch_cover)


@router.post("/media", response_model=MediaOut, status_code=201)
async def upload_media(
    library_id: uuid.UUID,
    ctx: CtxDep,
    state: State,
    file: UploadFile = File(...),
    kind: Literal["cover", "photo", "page"] = Query("photo"),
    corners: str | None = Form(
        None,
        max_length=500,
        description="JSON [[x, y] × 4]: top-left, top-right, bottom-right, bottom-left "
        "as fractions of the image; the area is cut out and straightened",
    ),
) -> Any:
    # Photos of pages go with notes, which every member may write (personal ones).
    ctx.require(library_id, Role.viewer if kind == "page" else Role.editor)
    points = None
    if corners is not None:
        try:
            points = _CORNERS.validate_json(corners)
        except ValidationError as exc:
            raise InvalidInput("invalid corners", field="corners") from exc
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise InvalidInput("image too large", code="image_too_large")
    media = store_image(
        ctx.db,
        state.settings,
        library_id=library_id,
        kind=kind,
        data=data,
        corners=[(x, y) for x, y in points] if points else None,
    )
    return MediaOut.model_validate(media, from_attributes=True)


@router.get("/media/{media_id}", response_class=FileResponse)
def get_media(
    library_id: uuid.UUID,
    media_id: uuid.UUID,
    ctx: CtxDep,
    state: State,
    size: Literal["200", "400", "1600", "full"] = "400",
) -> FileResponse:
    ctx.require(library_id, Role.viewer)
    media = ctx.db.get(Media, media_id)
    if media is None or media.library_id != library_id:
        raise NotFound("media not found")
    path = media_path(state.settings, media, size)
    if not path.is_file():
        raise NotFound("media file missing")
    # Media files never change (content-addressed), so they can be cached for long.
    return FileResponse(
        path,
        media_type="image/webp",
        headers={"Cache-Control": "private, max-age=31536000, immutable"},
    )


@router.get("/history", response_model=list[HistoryOut])
def history(
    library_id: uuid.UUID,
    ctx: CtxDep,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    before: datetime | None = None,
    limit: int = Query(100, ge=1, le=500),
) -> Any:
    rows = entities.history_for(
        ctx, library_id, entity_type=entity_type, entity_id=entity_id, before=before, limit=limit
    )
    return [HistoryOut.model_validate(r, from_attributes=True) for r in rows]


@router.post("/history/{group_id}/revert", response_model=RevertOut)
def revert(library_id: uuid.UUID, group_id: uuid.UUID, ctx: CtxDep) -> RevertOut:
    """Undo one operation (all changes made together)."""
    return RevertOut(group_id=entities.revert_group(ctx, library_id, group_id))
