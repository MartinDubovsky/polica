"""Libraries, memberships and people."""

import uuid

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from polica.db import Base
from polica.models.base import EntityMixin, IdMixin, SoftDeleteMixin, TimestampMixin


class Library(IdMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "libraries"

    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text, default=None)
    timezone: Mapped[str] = mapped_column(String(64), default="Europe/Bratislava")


class Membership(IdMixin, TimestampMixin, Base):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("library_id", "user_id"),)

    library_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("libraries.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(20))


class Person(EntityMixin, Base):
    """A household member (with or without an account) or a contact."""

    __tablename__ = "people"

    kind: Mapped[str] = mapped_column(String(20))  # household | contact
    name: Mapped[str] = mapped_column(String(200))
    is_organization: Mapped[bool] = mapped_column(default=False)
    email: Mapped[str | None] = mapped_column(String(320), default=None)
    phone: Mapped[str | None] = mapped_column(String(50), default=None)
    note: Mapped[str | None] = mapped_column(Text, default=None)
    color: Mapped[str | None] = mapped_column(String(20), default=None)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
