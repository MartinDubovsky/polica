"""Readings (who read what and when), loans of copies and calendar feeds."""

import uuid
from datetime import date, datetime

from sqlalchemy import Date, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from polica.db import Base, UTCDateTime, utcnow
from polica.models.base import EntityMixin, IdMixin, LibraryScopedMixin


class Reading(EntityMixin, Base):
    """One reading of a work by one or more people ("Čítanie").

    Dates may be imprecise (old records): ``*_precision`` says whether the date
    is exact (day), or only the month or year is known (the date is then the
    first day of that month or year).
    """

    __tablename__ = "readings"

    work_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("works.id", ondelete="CASCADE"), index=True
    )
    edition_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("editions.id", ondelete="SET NULL"), default=None
    )
    item_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("items.id", ondelete="SET NULL"), default=None
    )
    status: Mapped[str] = mapped_column(String(20), default="reading")  # reading|finished|abandoned
    started_on: Mapped[date | None] = mapped_column(Date, default=None)
    started_precision: Mapped[str] = mapped_column(String(10), default="day")
    finished_on: Mapped[date | None] = mapped_column(Date, default=None, index=True)
    finished_precision: Mapped[str] = mapped_column(String(10), default="day")
    progress_page: Mapped[int | None] = mapped_column(Integer, default=None)
    progress_percent: Mapped[int | None] = mapped_column(Integer, default=None)
    rating: Mapped[int | None] = mapped_column(Integer, default=None)
    review: Mapped[str | None] = mapped_column(Text, default=None)
    participants: Mapped[list["ReadingParticipant"]] = relationship(
        cascade="all, delete-orphan", order_by="ReadingParticipant.position", lazy="selectin"
    )


class ReadingParticipant(Base):
    __tablename__ = "reading_participants"

    reading_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("readings.id", ondelete="CASCADE"), primary_key=True
    )
    person_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("people.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    role: Mapped[str] = mapped_column(String(20), default="reader")
    position: Mapped[int] = mapped_column(Integer, default=0)


class Loan(EntityMixin, Base):
    """A copy lent to someone (``out``) or borrowed from someone (``in``)."""

    __tablename__ = "loans"

    item_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("items.id", ondelete="CASCADE"), index=True
    )
    direction: Mapped[str] = mapped_column(String(3))  # out | in
    person_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("people.id", ondelete="CASCADE"), index=True
    )
    lent_on: Mapped[date] = mapped_column(Date)
    due_on: Mapped[date | None] = mapped_column(Date, default=None, index=True)
    returned_on: Mapped[date | None] = mapped_column(Date, default=None)
    note: Mapped[str | None] = mapped_column(Text, default=None)


class CalendarFeed(IdMixin, LibraryScopedMixin, Base):
    """A secret iCal subscription link of one user for one library."""

    __tablename__ = "calendar_feeds"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
