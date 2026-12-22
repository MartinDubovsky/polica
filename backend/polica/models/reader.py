"""Where a user is in an ebook or audiobook, and their bookmarks."""

import uuid

from sqlalchemy import Float, ForeignKey, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from polica.db import Base
from polica.models.base import IdMixin, LibraryScopedMixin, TimestampMixin


class ReadingPosition(IdMixin, TimestampMixin, LibraryScopedMixin, Base):
    """The last place of one user in a file; personal, without history.

    An ebook has one row per file. The files of an audiobook are played as one, so
    there is one row per copy: ``file_id`` is the file being played.
    ``locator`` is an EPUB CFI, ``page:<n>`` of a PDF, or seconds in an audio file.
    """

    __tablename__ = "reading_positions"
    __table_args__ = (UniqueConstraint("user_id", "file_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("users.id", ondelete="CASCADE"))
    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("items.id", ondelete="CASCADE"), index=True
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("item_files.id", ondelete="CASCADE"), index=True
    )
    locator: Mapped[str] = mapped_column(String(1000))
    fraction: Mapped[float] = mapped_column(Float, default=0.0)  # of the whole book, 0–1
    # where the user began: a reading is recorded only after real progress
    start_fraction: Mapped[float] = mapped_column(Float, default=0.0)
    speed: Mapped[float | None] = mapped_column(Float, default=None)  # of playing this book


class Bookmark(IdMixin, TimestampMixin, LibraryScopedMixin, Base):
    """A place in a file a user marked; personal, without history."""

    __tablename__ = "bookmarks"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    file_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("item_files.id", ondelete="CASCADE"), index=True
    )
    locator: Mapped[str] = mapped_column(String(1000))
    fraction: Mapped[float] = mapped_column(Float, default=0.0)
    label: Mapped[str] = mapped_column(String(300), default="")
