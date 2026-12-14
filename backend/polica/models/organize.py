"""Organisation: user-defined lists of works and saved views."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from polica.db import Base, UTCDateTime, utcnow
from polica.models.base import EntityMixin


class WorkList(EntityMixin, Base):
    """A list of works ("Zoznam"), shared in the library or personal."""

    __tablename__ = "lists"

    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text, default=None)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), default=None, index=True
    )
    entries: Mapped[list["ListEntry"]] = relationship(
        cascade="all, delete-orphan", order_by="ListEntry.position", lazy="selectin"
    )


class ListEntry(Base):
    __tablename__ = "list_entries"

    list_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("lists.id", ondelete="CASCADE"), primary_key=True
    )
    work_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("works.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    position: Mapped[int] = mapped_column(Integer, default=0)
    added_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class SavedView(EntityMixin, Base):
    """A saved filter + sort + display mode + columns ("Pohľad")."""

    __tablename__ = "views"

    name: Mapped[str] = mapped_column(String(200))
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), default=None, index=True
    )
    filter: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    sort: Mapped[str] = mapped_column(String(20), default="title")
    descending: Mapped[bool] = mapped_column(Boolean, default=False)
    mode: Mapped[str] = mapped_column(String(10), default="grid")
    columns: Mapped[list[str]] = mapped_column(JSON, default=list)
    position: Mapped[int] = mapped_column(Integer, default=0)
