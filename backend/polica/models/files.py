"""Ebook and audiobook files, the import queue and per-library file settings."""

import uuid
from typing import Any

from sqlalchemy import JSON, BigInteger, Boolean, Float, ForeignKey, Index, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from polica.db import Base
from polica.models.base import EntityMixin, IdMixin, LibraryScopedMixin, TimestampMixin


class ItemFile(EntityMixin, Base):
    """One file of a digital copy ("Súbor").

    ``path`` is relative to the library directory (``/library``). It is an internal
    detail of the storage, not part of the record's history: the app moves the file
    when the title or the author changes. An audiobook in several files has one row
    per file, ordered by ``position``.
    """

    __tablename__ = "item_files"
    __table_args__ = (Index("ix_item_files_lib_sha", "library_id", "sha256"),)

    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("items.id", ondelete="CASCADE"), index=True
    )
    path: Mapped[str] = mapped_column(String(1000), default="")
    format: Mapped[str] = mapped_column(String(10))  # epub | pdf | mp3 | m4b
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    original_name: Mapped[str | None] = mapped_column(String(300), default=None)
    title: Mapped[str | None] = mapped_column(String(500), default=None)  # name of the track
    position: Mapped[int] = mapped_column(Integer, default=0)
    page_count: Mapped[int | None] = mapped_column(Integer, default=None)
    duration_seconds: Mapped[float | None] = mapped_column(Float, default=None)
    # [{"title": ..., "start": seconds}], in order; empty when the file has none
    chapters: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class FileImport(IdMixin, TimestampMixin, LibraryScopedMixin, Base):
    """One book on its way into the library: an ebook, or the files of one audiobook.

    The files wait in ``<library dir>/.incoming/<id>/``. ``files`` lists them,
    ``found`` holds what was read from them and from the catalogues, ``candidates``
    the works they may belong to. Not library content: no history, no trash.
    """

    __tablename__ = "file_imports"

    source: Mapped[str] = mapped_column(String(10))  # upload | dropin
    # uploading | pending | processing | review | duplicate | failed | done
    status: Mapped[str] = mapped_column(String(12), default="uploading", index=True)
    # why it waits or failed: a code the UI translates
    reason: Mapped[str | None] = mapped_column(String(40), default=None)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    # the work the user is adding the file to (from its page)
    work_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("works.id", ondelete="CASCADE"), default=None
    )
    label: Mapped[str] = mapped_column(String(300), default="")
    files: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    found: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    candidates: Mapped[list[str]] = mapped_column(JSON, default=list)
    result_work_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("works.id", ondelete="SET NULL"), default=None
    )
    group_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, default=None)


class FileSettings(Base):
    """How one library stores and accepts files; a missing row means the defaults."""

    __tablename__ = "file_settings"

    library_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("libraries.id", ondelete="CASCADE"), primary_key=True
    )
    # Folder of the library inside the library directory; empty = the directory itself.
    folder: Mapped[str] = mapped_column(String(100), default="", unique=True)
    folder_template: Mapped[str | None] = mapped_column(String(300), default=None)
    name_template: Mapped[str | None] = mapped_column(String(300), default=None)
    auto_add: Mapped[bool] = mapped_column(Boolean, default=True)
    list_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("lists.id", ondelete="SET NULL"), default=None
    )
