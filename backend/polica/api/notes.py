"""Notes overview, tags, Markdown export and OCR of page photos.

Creating, editing, trash and undo of single notes use the generic ``/notes``
routes; this router is included before them."""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from polica import ocr
from polica.api.browse import NoteOut, WorkCard
from polica.api.deps import CtxDep, State
from polica.api.entities import to_out
from polica.models import Work
from polica.services import browse as browse_svc
from polica.services import notes as svc
from polica.services.context import Role

router = APIRouter(prefix="/libraries/{library_id}", tags=["notes"])

# Words of the Markdown export, per UI language.
EXPORT_LABELS = {
    "sk": {"title": "Poznámky", "page": "s.", "note": "Poznámka", "quote": "Citát",
           "highlight": "Zvýraznenie"},
    "en": {"title": "Notes", "page": "p.", "note": "Note", "quote": "Quote",
           "highlight": "Highlight"},
    "de": {"title": "Notizen", "page": "S.", "note": "Notiz", "quote": "Zitat",
           "highlight": "Markierung"},
    "es": {"title": "Notas", "page": "p.", "note": "Nota", "quote": "Cita",
           "highlight": "Subrayado"},
}  # fmt: skip


class NoteView(BaseModel):
    note: NoteOut  # type: ignore[valid-type]
    work: WorkCard


class NotesOverview(BaseModel):
    items: list[NoteView]
    total: int


class TagCount(BaseModel):
    tag: str
    count: int


class OcrIn(BaseModel):
    media_id: uuid.UUID
    crop: tuple[svc.Fraction, svc.Fraction, svc.Fraction, svc.Fraction] | None = None
    languages: Annotated[list[svc.OcrLanguage], Field(min_length=1, max_length=5)] = ["sk"]


class OcrOut(BaseModel):
    text: str


class OcrInfo(BaseModel):
    languages: list[str]


def _query(
    ctx: Any,
    library_id: uuid.UUID,
    work_id: uuid.UUID | None,
    person_id: uuid.UUID | None,
    kind: list[svc.Kind],
    tag: str | None,
    q: str | None,
    personal: bool | None,
    limit: int,
    offset: int,
) -> svc.NotesPage:
    return svc.list_notes(
        ctx,
        library_id,
        work_id=work_id,
        person_id=person_id,
        kinds=list(kind),
        tag=tag,
        q=q,
        personal=personal,
        limit=limit,
        offset=offset,
    )


@router.get("/notes/overview", response_model=NotesOverview)
def notes_overview(
    library_id: uuid.UUID,
    ctx: CtxDep,
    work_id: uuid.UUID | None = None,
    person_id: uuid.UUID | None = None,
    kind: list[svc.Kind] = Query(default_factory=list),
    tag: str | None = Query(None, max_length=50),
    q: str | None = Query(None, max_length=200),
    personal: bool | None = None,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> Any:
    """Notes the user can see, newest first, with a card of the work."""
    page = _query(ctx, library_id, work_id, person_id, kind, tag, q, personal, limit, offset)
    works = list({n.work_id: ctx.db.get(Work, n.work_id) for n in page.notes}.values())
    cards = {
        c.id: WorkCard.model_validate(c, from_attributes=True)
        for c in browse_svc.cards(ctx, [w for w in works if w is not None])
    }
    return NotesOverview(
        items=[
            NoteView(note=to_out(NoteOut, svc.NOTE, ctx, n), work=cards[n.work_id])
            for n in page.notes
            if n.work_id in cards
        ],
        total=page.total,
    )


@router.get("/notes/tags", response_model=list[TagCount])
def note_tags(library_id: uuid.UUID, ctx: CtxDep) -> Any:
    return [TagCount(tag=t, count=n) for t, n in svc.tags(ctx, library_id)]


@router.get("/notes/export.md", response_class=Response)
def export_notes(
    library_id: uuid.UUID,
    ctx: CtxDep,
    work_id: uuid.UUID | None = None,
    person_id: uuid.UUID | None = None,
    kind: list[svc.Kind] = Query(default_factory=list),
    tag: str | None = Query(None, max_length=50),
    q: str | None = Query(None, max_length=200),
    personal: bool | None = None,
    lang: Literal["sk", "en", "de", "es"] = "sk",
) -> Response:
    """The filtered notes as a Markdown file, grouped by work."""
    page = _query(ctx, library_id, work_id, person_id, kind, tag, q, personal, 100_000, 0)
    text = svc.export_markdown(ctx, library_id, page.notes, labels=EXPORT_LABELS[lang])
    return Response(
        text,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="notes.md"'},
    )


@router.get("/ocr", response_model=OcrInfo)
def ocr_info(library_id: uuid.UUID, ctx: CtxDep) -> OcrInfo:
    """Languages OCR can read on this server (empty: OCR is not installed)."""
    ctx.require(library_id, Role.viewer)
    return OcrInfo(languages=sorted(ocr.installed_languages()))


@router.post("/ocr", response_model=OcrOut)
def run_ocr(library_id: uuid.UUID, body: OcrIn, ctx: CtxDep, state: State) -> OcrOut:
    """Recognize the text in the marked area of a page photo (nothing is saved)."""
    text = svc.recognize(
        ctx,
        state.settings,
        library_id,
        media_id=body.media_id,
        crop=body.crop,
        languages=list(body.languages),
    )
    return OcrOut(text=text)
