"""Reading and listening in the app: opening a book, the place in it, bookmarks."""

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from polica.api.browse import FileOut, NoteOut, ReadingOut, WorkCard
from polica.api.deps import CtxDep
from polica.api.entities import to_out
from polica.services import browse, files, notes, reading
from polica.services import reader as svc

router = APIRouter(prefix="/libraries/{library_id}", tags=["reader"])


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PositionOut(_Out):
    file_id: uuid.UUID
    locator: str
    fraction: float
    speed: float | None
    updated_at: datetime


class SavedOut(PositionOut):
    # a reading recorded because of this progress (the first in this book)
    recorded: Any = None


class BookmarkOut(_Out):
    id: uuid.UUID
    file_id: uuid.UUID
    locator: str
    fraction: float
    label: str
    created_at: datetime


class OpenBookOut(BaseModel):
    work: WorkCard
    edition_id: uuid.UUID
    item_id: uuid.UUID
    language: str | None
    file: FileOut  # type: ignore[valid-type]
    parts: list[FileOut]  # type: ignore[valid-type]
    position: PositionOut | None
    bookmarks: list[BookmarkOut]
    highlights: list[NoteOut]  # type: ignore[valid-type]
    person_id: uuid.UUID | None
    reading: ReadingOut | None  # type: ignore[valid-type]
    read_before: bool


class CurrentOut(BaseModel):
    """A book the user is in the middle of."""

    work: WorkCard
    file_id: uuid.UUID
    format: str
    fraction: float
    updated_at: datetime


@router.get("/files/{file_id}/open", response_model=OpenBookOut)
def open_book(library_id: uuid.UUID, file_id: uuid.UUID, ctx: CtxDep) -> Any:
    """What the reader or the player needs besides the file: the user's place,
    bookmarks and highlights, and all files of an audiobook in order."""
    o = svc.open_book(ctx, library_id, file_id)
    return OpenBookOut(
        work=WorkCard.model_validate(browse.cards(ctx, [o.book.work])[0], from_attributes=True),
        edition_id=o.book.edition.id,
        item_id=o.book.item.id,
        language=o.book.edition.language,
        file=to_out(FileOut, files.FILE, ctx, o.book.file),
        parts=[to_out(FileOut, files.FILE, ctx, f) for f in o.parts],
        position=PositionOut.model_validate(o.position) if o.position else None,
        bookmarks=[BookmarkOut.model_validate(b) for b in o.bookmarks],
        highlights=[to_out(NoteOut, notes.NOTE, ctx, n) for n in o.highlights],
        person_id=o.person.id if o.person else None,
        reading=to_out(ReadingOut, reading.READING, ctx, o.reading) if o.reading else None,
        read_before=o.read_before,
    )


@router.get("/files/{file_id}/position", response_model=PositionOut | None)
def position(library_id: uuid.UUID, file_id: uuid.UUID, ctx: CtxDep) -> Any:
    """The user's place (another device may have moved it)."""
    return svc.position_of(ctx, svc.load(ctx, library_id, file_id))


@router.put("/files/{file_id}/position", response_model=SavedOut)
def save_position(
    library_id: uuid.UUID, file_id: uuid.UUID, body: svc.PositionIn, ctx: CtxDep
) -> Any:
    saved = svc.save_position(ctx, library_id, file_id, body)
    out = SavedOut.model_validate(saved.position)
    if saved.recorded is not None:
        out.recorded = to_out(ReadingOut, reading.READING, ctx, saved.recorded)
    return out


@router.post("/files/{file_id}/bookmarks", response_model=BookmarkOut, status_code=201)
def add_bookmark(
    library_id: uuid.UUID, file_id: uuid.UUID, body: svc.BookmarkIn, ctx: CtxDep
) -> Any:
    return svc.add_bookmark(ctx, library_id, file_id, body)


@router.delete("/bookmarks/{bookmark_id}", status_code=204)
def delete_bookmark(library_id: uuid.UUID, bookmark_id: uuid.UUID, ctx: CtxDep) -> None:
    svc.delete_bookmark(ctx, library_id, bookmark_id)


@router.get("/in-progress", response_model=list[CurrentOut])
def in_progress(library_id: uuid.UUID, ctx: CtxDep) -> Any:
    """Ebooks and audiobooks the user is in the middle of, the last opened first."""
    rows = svc.recent(ctx, library_id)
    cards = {
        c.id: WorkCard.model_validate(c, from_attributes=True)
        for c in browse.cards(ctx, [r.work for r in rows])
    }
    return [
        CurrentOut(
            work=cards[r.work.id],
            file_id=r.file.id,
            format=r.file.format,
            fraction=r.position.fraction,
            updated_at=r.position.updated_at,
        )
        for r in rows
    ]
