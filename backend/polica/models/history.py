"""History of applied changes (audit trail and basis for undo)."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, ForeignKey, Index, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from polica.db import Base, UTCDateTime, utcnow
from polica.models.base import IdMixin


class HistoryEntry(IdMixin, Base):
    __tablename__ = "history"
    __table_args__ = (Index("ix_history_entity", "entity_type", "entity_id"),)

    library_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("libraries.id", ondelete="CASCADE"), index=True
    )
    group_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)  # one user operation
    at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    source: Mapped[str] = mapped_column(String(20))  # ui | mcp | import | system
    action: Mapped[str] = mapped_column(String(20))  # create | update | delete | restore
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[uuid.UUID] = mapped_column(Uuid)
    before: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    after: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    revert_of: Mapped[uuid.UUID | None] = mapped_column(Uuid, default=None)
    reverted_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, default=None)  # group id
    # Set for changes of personal records (lists, views): only this user sees them.
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, default=None)
