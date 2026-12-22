"""Book lookup and quick add, "do we have it?", media, history and undo."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, File, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field, TypeAdapter, ValidationError
from sqlalchemy.orm import Session

from polica.api import progress
from polica.api.deps import AppState, CtxDep, RequiredAuth, State
from polica.api.entities import out_model, to_out
from polica.media import MAX_UPLOAD_BYTES, media_path, store_image, thumbnail_webp
from polica.metadata.model import BookMetadata
from polica.metadata.providers import ObalkyKnih
from polica.models import Media
from polica.services import catalog, enrich, entities
from polica.services.books import AddBook, AddedBook, add_book
from polica.services.context import Ctx, Role
from polica.services.errors import Conflict, InvalidInput, NotFound, ServiceError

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

    return add_book(ctx, library_id, body, fetch_cover=_cover_fetcher(ctx.db, state, library_id))


def _cover_fetcher(db: Session, state: AppState, library_id: uuid.UUID) -> enrich.CoverFetcher:
    def fetch_cover(url: str) -> uuid.UUID | None:
        try:
            data = state.metadata.http.get_image(url)
            if not data:
                return None
            media = store_image(
                db, state.settings, library_id=library_id, kind="cover", data=data, source_url=url
            )
            return media.id
        except ServiceError:
            return None  # a missing cover must not block the book

    return fetch_cover


class EnrichStatus(BaseModel):
    enabled: bool  # Obálky knih is switched on for this server
    editions: int  # editions with an ISBN that can be looked up


class EnrichIn(BaseModel):
    # the selected books; none = the whole library
    work_ids: Annotated[list[uuid.UUID], Field(max_length=50_000)] | None = None


class SkippedBook(BaseModel):
    work_id: uuid.UUID
    title: str


class EnrichOut(BaseModel):
    checked: int
    found: int
    updated: int
    covers: int
    ratings: int
    descriptions: int
    tocs: int
    skipped: list[SkippedBook]  # the catalogue has faulty data about them
    group_id: uuid.UUID | None


def _obalky(state: AppState) -> ObalkyKnih | None:
    return next((p for p in state.metadata.providers if isinstance(p, ObalkyKnih)), None)


@router.get("/enrich/obalky-knih", response_model=EnrichStatus)
def enrich_status(library_id: uuid.UUID, ctx: CtxDep, state: State) -> EnrichStatus:
    ctx.require(library_id, Role.editor)
    return EnrichStatus(
        enabled=_obalky(state) is not None,
        editions=len(enrich.editions_to_check(ctx, library_id, None)),
    )


@router.post("/enrich/obalky-knih", response_model=EnrichOut, responses=progress.STREAMED)
def enrich_run(
    request: Request,
    library_id: uuid.UUID,
    body: EnrichIn,
    ctx: CtxDep,
    auth: RequiredAuth,
    state: State,
) -> Any:
    """Fill in covers, readers' ratings, annotations, tables of contents and links
    from Obálky knih (one undoable operation). Streams progress on request."""
    ctx.require(library_id, Role.editor)
    obalky = _obalky(state)
    if obalky is None:
        raise Conflict("Obálky knih is not enabled", code="obalky_knih_disabled")

    def records(isbns: list[str]) -> dict[str, BookMetadata]:
        try:
            return obalky.records(isbns, toc=True)
        except ServiceError:
            return {}  # one failed batch must not stop the rest

    def work(job: Ctx, report: progress.Progress | None = None) -> EnrichOut:
        r = enrich.run(
            job,
            library_id,
            records,
            _cover_fetcher(job.db, state, library_id),
            work_ids=body.work_ids,
            progress=report,
        )
        return EnrichOut(
            checked=r.checked,
            found=r.found,
            updated=r.updated,
            covers=r.covers,
            ratings=r.ratings,
            descriptions=r.descriptions,
            tocs=r.tocs,
            skipped=[SkippedBook(work_id=i, title=t) for i, t in r.skipped],
            group_id=r.group_id,
        )

    if not progress.wants_stream(request):
        return work(ctx)
    return progress.stream(state, auth, work, source="ui")


class GenresOut(BaseModel):
    checked: int  # works that had no genre
    updated: int
    missing: int  # works still without one
    group_id: uuid.UUID | None


@router.post("/enrich/genres", response_model=GenresOut, responses=progress.STREAMED)
def enrich_genres(
    request: Request,
    library_id: uuid.UUID,
    body: EnrichIn,
    ctx: CtxDep,
    auth: RequiredAuth,
    state: State,
) -> Any:
    """Give genres to works that have none, from their topics and the book catalogues
    (one undoable operation). Streams progress on request."""
    ctx.require(library_id, Role.editor)

    def work(job: Ctx, report: progress.Progress | None = None) -> GenresOut:
        r = enrich.fill_genres(
            job, library_id, state.metadata.subjects, work_ids=body.work_ids, progress=report
        )
        return GenresOut(
            checked=r.checked, updated=r.updated, missing=r.missing, group_id=r.group_id
        )

    if not progress.wants_stream(request):
        return work(ctx)
    return progress.stream(state, auth, work, source="ui")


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
