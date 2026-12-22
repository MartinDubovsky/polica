"""Notes, quotes and highlights of works, with photos of pages and OCR text."""

import uuid
from typing import Any

from sqlalchemy import JSON, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from polica.db import Base
from polica.models.base import EntityMixin


class Note(EntityMixin, Base):
    """A note, quote or highlight of a work ("Poznámka").

    ``attachments`` are photos of pages (media of kind ``page``), each optionally
    with the cut-out area ``crop`` = [x, y, w, h] as fractions of the photo.
    ``anchor`` ties a highlight to its place in an ebook: ``file_id``, ``locator``,
    ``fraction`` and ``color``; ``comment`` is the reader's own words to the marked text.
    ``search_key`` is the folded text and tags, for diacritics-insensitive search.
    A note with ``owner_user_id`` is personal: only that user sees it.
    """

    __tablename__ = "notes"

    work_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("works.id", ondelete="CASCADE"), index=True
    )
    edition_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("editions.id", ondelete="SET NULL"), default=None
    )
    person_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("people.id", ondelete="SET NULL"), default=None, index=True
    )
    kind: Mapped[str] = mapped_column(String(10), default="note")  # note | quote | highlight
    text: Mapped[str] = mapped_column(Text, default="")
    comment: Mapped[str | None] = mapped_column(Text, default=None)
    page: Mapped[str | None] = mapped_column(String(20), default=None)
    attachments: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    anchor: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True), default=None)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), default=None, index=True
    )
    search_key: Mapped[str] = mapped_column(Text, default="")
