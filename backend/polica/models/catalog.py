"""Catalog: works, editions, items, creators, series, wishes, locations, media.

Work → Edition → Item: a work is the abstract text, an edition is a specific
publication (ISBN, format), an item is the concrete copy the library holds.
Editions and works are linked many-to-many (omnibus editions, anthologies).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from polica.db import Base, UTCDateTime
from polica.models.base import EntityMixin, IdMixin, LibraryScopedMixin, TimestampMixin
from polica.text import fold


class Media(IdMixin, TimestampMixin, LibraryScopedMixin, Base):
    """An image stored by the app (cover, photo). Files live under ``data/media``."""

    __tablename__ = "media"

    kind: Mapped[str] = mapped_column(String(20))  # cover | photo
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    mime: Mapped[str] = mapped_column(String(50))
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    size_bytes: Mapped[int] = mapped_column(Integer)
    source_url: Mapped[str | None] = mapped_column(String(1000), default=None)


class Creator(EntityMixin, Base):
    """Author, illustrator, translator, narrator…"""

    __tablename__ = "creators"

    name: Mapped[str] = mapped_column(String(300))
    name_key: Mapped[str] = mapped_column(String(300), index=True)  # folded, for matching
    sort_name: Mapped[str | None] = mapped_column(String(300), default=None)
    note: Mapped[str | None] = mapped_column(Text, default=None)
    external_ids: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    @validates("name")
    def _set_key(self, _key: str, value: str) -> str:
        self.name_key = fold(value)
        return value


class Series(EntityMixin, Base):
    __tablename__ = "series"

    name: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text, default=None)
    total_parts: Mapped[int | None] = mapped_column(Integer, default=None)


class Work(EntityMixin, Base):
    __tablename__ = "works"

    title: Mapped[str] = mapped_column(String(500))
    title_key: Mapped[str] = mapped_column(String(500), index=True)  # folded, for matching
    subtitle: Mapped[str | None] = mapped_column(String(500), default=None)
    original_title: Mapped[str | None] = mapped_column(String(500), default=None)
    original_language: Mapped[str | None] = mapped_column(String(10), default=None)
    first_published_year: Mapped[int | None] = mapped_column(Integer, default=None)
    description: Mapped[str | None] = mapped_column(Text, default=None)
    audience: Mapped[str | None] = mapped_column(String(20), default=None)
    series_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("series.id", ondelete="SET NULL"), default=None, index=True
    )
    series_position: Mapped[float | None] = mapped_column(Float, default=None)
    external_links: Mapped[list[str]] = mapped_column(JSON, default=list)
    external_ids: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    contributors: Mapped[list[WorkContributor]] = relationship(
        cascade="all, delete-orphan", order_by="WorkContributor.position", lazy="selectin"
    )
    subjects: Mapped[list[WorkSubject]] = relationship(
        cascade="all, delete-orphan", order_by="WorkSubject.name", lazy="selectin"
    )

    genres: Mapped[list[WorkGenre]] = relationship(
        cascade="all, delete-orphan", order_by="WorkGenre.genre", lazy="selectin"
    )

    @validates("title")
    def _set_key(self, _key: str, value: str) -> str:
        self.title_key = fold(value)
        return value


class WorkContributor(Base):
    __tablename__ = "work_contributors"

    work_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("works.id", ondelete="CASCADE"), primary_key=True
    )
    creator_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("creators.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    role: Mapped[str] = mapped_column(String(20), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, default=0)


class WorkGenre(Base):
    """A genre from the fixed list (``polica.genres``)."""

    __tablename__ = "work_genres"

    work_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("works.id", ondelete="CASCADE"), primary_key=True
    )
    genre: Mapped[str] = mapped_column(String(30), primary_key=True, index=True)


class WorkSubject(Base):
    """A free-text topic."""

    __tablename__ = "work_subjects"

    work_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("works.id", ondelete="CASCADE"), primary_key=True
    )
    name: Mapped[str] = mapped_column(String(200), primary_key=True, index=True)


class Edition(EntityMixin, Base):
    __tablename__ = "editions"
    __table_args__ = (Index("ix_editions_lib_isbn13", "library_id", "isbn13"),)

    format: Mapped[str] = mapped_column(String(20))
    title: Mapped[str | None] = mapped_column(String(500), default=None)  # overrides work title
    subtitle: Mapped[str | None] = mapped_column(String(500), default=None)
    isbn13: Mapped[str | None] = mapped_column(String(13), default=None)
    isbn10: Mapped[str | None] = mapped_column(String(10), default=None)
    identifiers: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    publisher: Mapped[str | None] = mapped_column(String(300), default=None)
    published_year: Mapped[int | None] = mapped_column(Integer, default=None)
    language: Mapped[str | None] = mapped_column(String(10), default=None)
    page_count: Mapped[int | None] = mapped_column(Integer, default=None)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, default=None)
    binding: Mapped[str | None] = mapped_column(String(50), default=None)
    dimensions: Mapped[str | None] = mapped_column(String(100), default=None)
    edition_statement: Mapped[str | None] = mapped_column(String(200), default=None)
    description: Mapped[str | None] = mapped_column(Text, default=None)
    cover_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("media.id", ondelete="SET NULL"), default=None
    )
    metadata_source: Mapped[str | None] = mapped_column(String(100), default=None)
    metadata_fetched_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)
    # Readers' rating from an external catalogue (Obálky knih), 0–5; not a household rating.
    community_rating: Mapped[float | None] = mapped_column(Float, default=None)
    community_rating_count: Mapped[int | None] = mapped_column(Integer, default=None)
    community_rating_source: Mapped[str | None] = mapped_column(String(50), default=None)
    # Table of contents (scanned by a library): its text, searchable, and a link to the PDF.
    toc_text: Mapped[str | None] = mapped_column(Text, default=None)
    toc_url: Mapped[str | None] = mapped_column(String(1000), default=None)

    works: Mapped[list[EditionWork]] = relationship(
        cascade="all, delete-orphan", order_by="EditionWork.position", lazy="selectin"
    )
    contributors: Mapped[list[EditionContributor]] = relationship(
        cascade="all, delete-orphan", order_by="EditionContributor.position", lazy="selectin"
    )


class EditionWork(Base):
    __tablename__ = "edition_works"

    edition_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("editions.id", ondelete="CASCADE"), primary_key=True
    )
    work_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("works.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    position: Mapped[int] = mapped_column(Integer, default=0)


class EditionContributor(Base):
    """Edition-specific contributors: translator, narrator, illustrator of this edition."""

    __tablename__ = "edition_contributors"

    edition_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("editions.id", ondelete="CASCADE"), primary_key=True
    )
    creator_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("creators.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    role: Mapped[str] = mapped_column(String(20), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, default=0)


class Room(EntityMixin, Base):
    __tablename__ = "rooms"

    name: Mapped[str] = mapped_column(String(200))
    position: Mapped[int] = mapped_column(Integer, default=0)
    note: Mapped[str | None] = mapped_column(Text, default=None)


class Bookcase(EntityMixin, Base):
    __tablename__ = "bookcases"

    room_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("rooms.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    position: Mapped[int] = mapped_column(Integer, default=0)
    note: Mapped[str | None] = mapped_column(Text, default=None)


class Shelf(EntityMixin, Base):
    __tablename__ = "shelves"

    bookcase_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("bookcases.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    position: Mapped[int] = mapped_column(Integer, default=0)  # 0 = top
    width_cm: Mapped[float | None] = mapped_column(Float, default=None)


class Item(EntityMixin, Base):
    """A concrete copy: a physical book or a digital file."""

    __tablename__ = "items"

    edition_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("editions.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(20))  # physical | digital
    ownership: Mapped[str] = mapped_column(String(20), default="owned")
    shelf_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("shelves.id", ondelete="SET NULL"), default=None, index=True
    )
    shelf_position: Mapped[int | None] = mapped_column(Integer, default=None)
    condition: Mapped[str | None] = mapped_column(String(20), default=None)
    signed: Mapped[bool] = mapped_column(Boolean, default=False)
    first_edition: Mapped[bool] = mapped_column(Boolean, default=False)
    inscription: Mapped[str | None] = mapped_column(Text, default=None)
    inscription_from: Mapped[str | None] = mapped_column(String(200), default=None)
    acquired_on: Mapped[date | None] = mapped_column(Date, default=None)
    acquired_from: Mapped[str | None] = mapped_column(String(300), default=None)
    gift_from_person_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("people.id", ondelete="SET NULL"), default=None
    )
    price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), default=None)
    estimated_value: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), default=None)
    currency: Mapped[str | None] = mapped_column(String(3), default=None)
    note: Mapped[str | None] = mapped_column(Text, default=None)
    # Where the spine is on a shelf photo: {"photo_id", "x", "y", "w", "h"} as
    # fractions of the straightened photo.
    spine_box: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)


class ShelfPhoto(EntityMixin, Base):
    """A photo of a bookcase (or one shelf): shown on the map and queued for Claude.

    ``original_id`` is the uploaded photo, ``media_id`` what is shown: the straightened
    and cropped version once the corners are set, otherwise the original.
    """

    __tablename__ = "shelf_photos"

    bookcase_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("bookcases.id", ondelete="CASCADE"), index=True
    )
    shelf_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("shelves.id", ondelete="SET NULL"), default=None
    )
    original_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("media.id"))
    media_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("media.id"))
    # Corners of the bookcase on the original (TL, TR, BR, BL), fractions of its size.
    corners: Mapped[list[list[float]] | None] = mapped_column(JSON, default=None)
    enhanced: Mapped[bool] = mapped_column(Boolean, default=False)
    # Shelf strips on the shown photo: {shelf_id: [top, bottom]} as fractions of height.
    shelf_bounds: Mapped[dict[str, list[float]]] = mapped_column(JSON, default=dict)
    # Processing by Claude: none (only for the map) | queued | done | problem
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)
    status_note: Mapped[str | None] = mapped_column(Text, default=None)
    change_set_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("change_sets.id", ondelete="SET NULL"), default=None
    )
    note: Mapped[str | None] = mapped_column(Text, default=None)


class Wish(EntityMixin, Base):
    __tablename__ = "wishes"

    person_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("people.id", ondelete="CASCADE"), index=True
    )
    work_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("works.id", ondelete="CASCADE"), index=True
    )
    edition_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("editions.id", ondelete="SET NULL"), default=None
    )
    kind: Mapped[str] = mapped_column(String(10))  # read | buy
    priority: Mapped[int] = mapped_column(Integer, default=0)
    note: Mapped[str | None] = mapped_column(Text, default=None)
