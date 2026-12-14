"""Proposals ("Sada návrhov" / "Návrh zmeny") and the OAuth records behind MCP access.

Claude never writes library content directly: every MCP write becomes a ``Change``
in a ``ChangeSet`` that a manager approves or rejects.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, Float, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from polica.db import Base, UTCDateTime, utcnow
from polica.models.base import IdMixin, LibraryScopedMixin


class ChangeSet(IdMixin, LibraryScopedMixin, Base):
    __tablename__ = "change_sets"

    title: Mapped[str] = mapped_column(String(200))
    summary: Mapped[str | None] = mapped_column(Text, default=None)
    source: Mapped[str] = mapped_column(String(20), default="mcp")
    client_name: Mapped[str | None] = mapped_column(String(200), default=None)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), default=None, index=True
    )
    # pending (nothing decided) | partial | done (nothing left to decide)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)
    changes: Mapped[list["Change"]] = relationship(
        order_by="Change.position", cascade="all, delete-orphan", lazy="selectin"
    )


class Change(IdMixin, LibraryScopedMixin, Base):
    __tablename__ = "changes"

    change_set_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("change_sets.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    op: Mapped[str] = mapped_column(String(10))  # create | update | delete | move
    entity_type: Mapped[str] = mapped_column(String(40))
    # The target; for ``create`` filled in once the change is applied.
    entity_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, default=None, index=True)
    # Temporary name of a proposed new record; other changes refer to it as "$ref:<name>".
    ref: Mapped[str | None] = mapped_column(String(64), default=None)
    data: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    # What a manager applied instead of ``data`` ("approve with changes").
    applied_data: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    before: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)
    base_version: Mapped[int | None] = mapped_column(Integer, default=None)
    reason: Mapped[str | None] = mapped_column(Text, default=None)
    confidence: Mapped[float | None] = mapped_column(Float, default=None)
    evidence: Mapped[str | None] = mapped_column(String(500), default=None)
    warnings: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON, default=None)
    # pending | approved | modified | rejected | conflict | withdrawn | expired
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    decided_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)
    comment: Mapped[str | None] = mapped_column(Text, default=None)
    history_group_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, default=None)
    # Idempotency key of the MCP call that created the change.
    call_key: Mapped[str | None] = mapped_column(String(100), default=None, index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


# ---------------------------------------------------------------- OAuth for MCP


class OAuthClient(IdMixin, Base):
    """A client registered through OAuth dynamic client registration (e.g. claude.ai)."""

    __tablename__ = "oauth_clients"

    client_id: Mapped[str] = mapped_column(String(64), unique=True)
    # The registration response is needed verbatim to authenticate the client later.
    info: Mapped[dict[str, Any]] = mapped_column(JSON)
    client_name: Mapped[str | None] = mapped_column(String(200), default=None)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)


class OAuthRequest(IdMixin, Base):
    """An authorization request waiting for the user's consent (minutes)."""

    __tablename__ = "oauth_requests"

    key_hash: Mapped[str] = mapped_column(String(64), unique=True)
    client_id: Mapped[str] = mapped_column(String(64))
    params: Mapped[dict[str, Any]] = mapped_column(JSON)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)


class McpGrant(IdMixin, LibraryScopedMixin, Base):
    """Access of one OAuth client, on behalf of one user, to one library."""

    __tablename__ = "mcp_grants"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    client_id: Mapped[str] = mapped_column(String(64))
    client_name: Mapped[str | None] = mapped_column(String(200), default=None)
    scopes: Mapped[str] = mapped_column(String(200))  # space separated
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    last_used_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)


class OAuthCode(IdMixin, Base):
    __tablename__ = "oauth_codes"

    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    grant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("mcp_grants.id", ondelete="CASCADE")
    )
    client_id: Mapped[str] = mapped_column(String(64))
    code_challenge: Mapped[str] = mapped_column(String(128))
    redirect_uri: Mapped[str] = mapped_column(String(2000))
    redirect_uri_explicit: Mapped[bool] = mapped_column(Boolean, default=True)
    scopes: Mapped[str] = mapped_column(String(200))
    resource: Mapped[str | None] = mapped_column(String(2000), default=None)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    used: Mapped[bool] = mapped_column(Boolean, default=False)


class McpToken(IdMixin, Base):
    """Access and refresh tokens; only a hash is stored."""

    __tablename__ = "mcp_tokens"

    grant_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("mcp_grants.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(10))  # access | refresh
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    scopes: Mapped[str] = mapped_column(String(200))
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
