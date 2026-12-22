"""Notes, quotes and highlights: entity spec, the notes overview with search, the
Markdown export and OCR of page photos."""

import uuid
from collections import Counter
from dataclasses import dataclass
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import event, func, or_, select
from sqlalchemy.orm import Mapper

from polica import ocr
from polica.config import Settings
from polica.media import open_image
from polica.models import EditionWork, Item, ItemFile, Media, Note, Work
from polica.services import catalog, entities, libraries
from polica.services.context import Ctx, Role
from polica.services.entities import EntitySpec, Reference, apply_personal, count_where
from polica.services.errors import InvalidInput, NotFound
from polica.text import fold

Kind = Literal["note", "quote", "highlight"]
Text = Annotated[str, StringConstraints(max_length=20_000)]
Page = Annotated[str, StringConstraints(strip_whitespace=True, max_length=20)]
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
Fraction = Annotated[float, Field(ge=0, le=1)]
OcrLanguage = Literal["sk", "cs", "en", "de", "es"]
MAX_ATTACHMENTS = 20
MAX_TAGS = 30


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


# [x, y, w, h]; a list, not a tuple, so the client types stay plain arrays.
Crop = Annotated[list[Fraction], Field(min_length=4, max_length=4)]


class Attachment(_In):
    """A photo of a page; ``crop`` = [x, y, w, h] is the marked area (fractions)."""

    media_id: uuid.UUID
    crop: Crop | None = None

    @model_validator(mode="after")
    def _crop_inside(self) -> Attachment:
        if self.crop is not None:
            x, y, w, h = self.crop
            if w < 0.01 or h < 0.01 or x + w > 1.0001 or y + h > 1.0001:
                raise ValueError("the marked area must lie inside the photo")
        return self


class Anchor(_In):
    """The place of a highlight in an ebook: an EPUB CFI, or ``page:<n>:`` with the
    marked areas of a PDF page."""

    file_id: uuid.UUID
    locator: Annotated[str, StringConstraints(min_length=1, max_length=4000)]
    fraction: Fraction = 0.0
    color: Literal["yellow", "blue", "green", "violet"] = "yellow"


Attachments = Annotated[list[Attachment], Field(max_length=MAX_ATTACHMENTS)]
Tags = Annotated[list[Tag], Field(max_length=MAX_TAGS)]


class NoteUpdate(_In):
    work_id: uuid.UUID | None = None
    edition_id: uuid.UUID | None = None
    person_id: uuid.UUID | None = None
    kind: Kind | None = None
    text: Text | None = None
    comment: Text | None = None
    page: Page | None = None
    attachments: Attachments | None = None
    anchor: Anchor | None = None
    tags: Tags | None = None
    personal: bool | None = None


class NoteCreate(NoteUpdate):
    work_id: uuid.UUID
    kind: Kind = "note"
    text: Text = ""
    attachments: Attachments = Field(default_factory=list)
    tags: Tags = Field(default_factory=list)
    personal: bool = False


def _snapshot(ctx: Ctx, obj: Note) -> dict[str, Any]:
    return {"personal": obj.owner_user_id is not None}


def _apply(ctx: Ctx, obj: Note, data: dict[str, Any]) -> None:
    apply_personal(ctx, NOTE, obj, data)


def _validate(ctx: Ctx, library_id: uuid.UUID, data: dict[str, Any], obj: Any) -> None:
    work_id = data.get("work_id") or (obj.work_id if obj else None)
    edition_id = data.get("edition_id", obj.edition_id if obj else None)
    if edition_id and work_id:
        linked = ctx.db.scalar(
            select(EditionWork.edition_id).where(
                EditionWork.edition_id == edition_id, EditionWork.work_id == work_id
            )
        )
        if linked is None:
            raise InvalidInput("edition is not of this work", field="edition_id")
    if data.get("attachments") is not None:
        cleaned = []
        for att in data["attachments"]:
            media = ctx.db.get(Media, uuid.UUID(str(att["media_id"])))
            if media is None or media.library_id != library_id or media.kind != "page":
                raise InvalidInput(
                    "referenced record not found", field="attachments", entity="media"
                )
            crop = att.get("crop")
            cleaned.append(
                {
                    "media_id": str(media.id),
                    "crop": [round(float(v), 4) for v in crop] if crop is not None else None,
                }
            )
        data["attachments"] = cleaned
    if data.get("anchor") is not None:
        file = ctx.db.get(ItemFile, uuid.UUID(str(data["anchor"]["file_id"])))
        in_work = file is not None and ctx.db.scalar(
            select(EditionWork.edition_id)
            .join(Item, Item.edition_id == EditionWork.edition_id)
            .where(Item.id == file.item_id, EditionWork.work_id == work_id)
        )
        if file is None or file.library_id != library_id or not in_work:
            raise InvalidInput("referenced record not found", field="anchor", entity="file")
        data["anchor"] = {**data["anchor"], "file_id": str(file.id)}
    if data.get("tags") is not None:
        data["tags"] = list(dict.fromkeys(data["tags"]))
    text = data.get("text", obj.text if obj else "")
    attachments = data.get("attachments", obj.attachments if obj else [])
    if not (text or "").strip() and not attachments:
        raise InvalidInput("a note needs text or a photo of a page", field="text")


NOTE: EntitySpec = entities.register(
    EntitySpec(
        "note",
        Note,
        NoteCreate,
        NoteUpdate,
        write_role=Role.viewer,  # everyone may keep personal notes
        shared_role=Role.editor,
        owner_field="owner_user_id",
        references={
            "work_id": Reference("work"),
            "edition_id": Reference("edition"),
            "person_id": Reference("person"),
        },
        nested_snapshot=_snapshot,
        nested_apply=_apply,
        validate=_validate,
    )
)


@event.listens_for(Note, "before_insert")
@event.listens_for(Note, "before_update")
def _search_key(_mapper: Mapper[Note], _conn: Any, note: Note) -> None:
    note.search_key = fold(
        " ".join([note.text or "", note.comment or "", note.page or "", *(note.tags or [])])
    )


# Notes go to the trash with their work; a person named on notes cannot be deleted.
def _work_dependants(ctx: Ctx, work: Any) -> list[tuple[EntitySpec, Any]]:
    # Other users' personal notes stay; they are hidden while the work is in the trash.
    return [
        (NOTE, n)
        for n in ctx.db.scalars(
            select(Note).where(
                Note.work_id == work.id,
                Note.deleted_at.is_(None),
                or_(Note.owner_user_id.is_(None), Note.owner_user_id == ctx.actor.user_id),
            )
        )
    ]


_previous_work_dependants = catalog.WORK.dependants


def _work_dependants_all(ctx: Ctx, work: Any) -> list[tuple[EntitySpec, Any]]:
    previous = _previous_work_dependants(ctx, work) if _previous_work_dependants else []
    return [*previous, *_work_dependants(ctx, work)]


catalog.WORK.dependants = _work_dependants_all

_previous_person_in_use = libraries.PERSON.in_use


def _person_in_use(ctx: Ctx, person: Any) -> list[tuple[str, int]]:
    previous = _previous_person_in_use(ctx, person) if _previous_person_in_use else []
    return [*previous, ("note", count_where(ctx.db, Note, Note.person_id == person.id))]


libraries.PERSON.in_use = _person_in_use


# ---------------------------------------------------------------- overview


@dataclass
class NotesPage:
    notes: list[Note]
    total: int


def _visible(ctx: Ctx, library_id: uuid.UUID) -> Any:
    return (
        select(Note)
        .join(Work, Work.id == Note.work_id)
        .where(
            Note.library_id == library_id,
            Note.deleted_at.is_(None),
            Work.deleted_at.is_(None),
            or_(Note.owner_user_id.is_(None), Note.owner_user_id == ctx.actor.user_id),
        )
    )


def _like(token: str) -> str:
    escaped = token.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def list_notes(
    ctx: Ctx,
    library_id: uuid.UUID,
    *,
    work_id: uuid.UUID | None = None,
    person_id: uuid.UUID | None = None,
    kinds: list[str] | None = None,
    tag: str | None = None,
    q: str | None = None,
    personal: bool | None = None,
    limit: int = 50,
    offset: int = 0,
) -> NotesPage:
    """Notes the user can see, newest first; ``q`` searches text, page and tags."""
    ctx.require(library_id, Role.viewer)
    stmt = _visible(ctx, library_id)
    if work_id is not None:
        stmt = stmt.where(Note.work_id == work_id)
    if person_id is not None:
        stmt = stmt.where(Note.person_id == person_id)
    if kinds:
        stmt = stmt.where(Note.kind.in_(kinds))
    if personal is not None:
        owner = Note.owner_user_id
        stmt = stmt.where(owner.is_not(None) if personal else owner.is_(None))
    for token in fold(q or "").split()[:10]:
        stmt = stmt.where(Note.search_key.like(_like(token), escape="\\"))
    rows = list(ctx.db.scalars(stmt.order_by(Note.id.desc())))
    if tag:
        rows = [n for n in rows if tag in (n.tags or [])]  # JSON list: filter here
    total = len(rows)
    return NotesPage(notes=rows[offset : offset + max(1, min(limit, 500))], total=total)


def tags(ctx: Ctx, library_id: uuid.UUID) -> list[tuple[str, int]]:
    """Tags of the notes the user can see, most used first."""
    ctx.require(library_id, Role.viewer)
    counts: Counter[str] = Counter()
    for row in ctx.db.scalars(_visible(ctx, library_id).with_only_columns(Note.tags)):
        counts.update(row or [])
    return sorted(counts.items(), key=lambda kv: (-kv[1], fold(kv[0])))


def count_for_work(ctx: Ctx, library_id: uuid.UUID, work_id: uuid.UUID) -> int:
    stmt = _visible(ctx, library_id).where(Note.work_id == work_id)
    return int(ctx.db.scalar(stmt.with_only_columns(func.count())) or 0)


# ---------------------------------------------------------------- export

KIND_PREFIX = {"note": "", "quote": "> ", "highlight": "> "}


def export_markdown(
    ctx: Ctx, library_id: uuid.UUID, notes: list[Note], *, labels: dict[str, str]
) -> str:
    """Notes grouped by work, as Markdown. ``labels`` holds translated words
    (``title``, ``page``, ``quote``, ``highlight``, ``note``)."""
    ctx.require(library_id, Role.viewer)
    by_work: dict[uuid.UUID, list[Note]] = {}
    for note in notes:
        by_work.setdefault(note.work_id, []).append(note)
    works = {w.id: w for w in ctx.db.scalars(select(Work).where(Work.id.in_(list(by_work))))}
    lines = [f"# {labels['title']}", ""]
    for work_id in sorted(by_work, key=lambda w: fold(works[w].title) if w in works else ""):
        work = works.get(work_id)
        lines += [f"## {work.title if work else '?'}", ""]
        for note in sorted(by_work[work_id], key=lambda n: n.id):
            prefix = KIND_PREFIX.get(note.kind, "")
            body = (note.text or "").strip().splitlines() or [""]
            lines += [f"{prefix}{line}".rstrip() for line in body]
            if note.comment:
                lines += ["", *note.comment.strip().splitlines()]
            meta = [labels.get(note.kind, note.kind)]
            if note.page:
                meta.append(f"{labels['page']} {note.page}")
            meta += [f"#{t}" for t in note.tags or []]
            lines += ["", f"*{' · '.join(meta)}*", ""]
    return "\n".join(lines).rstrip() + "\n"


# ---------------------------------------------------------------- OCR


def recognize(
    ctx: Ctx,
    settings: Settings,
    library_id: uuid.UUID,
    *,
    media_id: uuid.UUID,
    crop: list[float] | None,
    languages: list[str],
) -> str:
    """Text in the marked area of a page photo, or on a photographed cover."""
    ctx.require(library_id, Role.viewer)
    media = ctx.db.get(Media, media_id)
    if media is None or media.library_id != library_id or media.kind not in ("page", "cover"):
        raise NotFound("media not found")
    img = open_image(settings, media, "full")
    if crop is not None:
        x, y, w, h = crop
        box = (
            round(x * img.width),
            round(y * img.height),
            round(min(1.0, x + w) * img.width),
            round(min(1.0, y + h) * img.height),
        )
        if box[2] - box[0] < 8 or box[3] - box[1] < 8:
            raise InvalidInput("the marked area is too small", field="crop")
        img = img.crop(box)
    return ocr.recognize(img, languages)
