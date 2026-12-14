"""Who is acting and through which channel. Every service call receives a ``Ctx``."""

import uuid
from dataclasses import dataclass, field
from enum import IntEnum, StrEnum
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from polica.db import uuid7
from polica.models import Library, Membership
from polica.services.errors import Forbidden, NotFound

Source = Literal["ui", "mcp", "import", "system"]


class Role(StrEnum):
    viewer = "viewer"
    editor = "editor"
    manager = "manager"
    owner = "owner"


class _Rank(IntEnum):
    viewer = 1
    editor = 2
    manager = 3
    owner = 4


def role_at_least(role: str, minimum: Role) -> bool:
    return _Rank[role] >= _Rank[minimum.value]


@dataclass
class Actor:
    user_id: uuid.UUID | None
    source: Source = "ui"
    is_instance_admin: bool = False
    # Internal bookkeeping done by the app itself (never from a request).
    system: bool = False


@dataclass
class Ctx:
    db: Session
    actor: Actor
    # All history entries written through this context form one undoable operation.
    group_id: uuid.UUID = field(default_factory=uuid7)
    _roles: dict[uuid.UUID, str | None] = field(default_factory=dict)

    def role_in(self, library_id: uuid.UUID) -> str | None:
        if library_id not in self._roles:
            role = None
            if self.actor.user_id is not None:
                role = self.db.scalar(
                    select(Membership.role)
                    .join(Library, Library.id == Membership.library_id)
                    .where(
                        Membership.library_id == library_id,
                        Membership.user_id == self.actor.user_id,
                        Library.deleted_at.is_(None),
                    )
                )
            self._roles[library_id] = role
        return self._roles[library_id]

    def require(self, library_id: uuid.UUID, minimum: Role = Role.viewer) -> str:
        """Raise unless the actor is a member with at least ``minimum`` role.

        Non-members get ``NotFound`` so that the existence of a library is not revealed.
        """
        if self.actor.system:
            return Role.owner.value
        role = self.role_in(library_id)
        if role is None:
            raise NotFound("library not found")
        if not role_at_least(role, minimum):
            raise Forbidden("insufficient role", required=minimum.value)
        return role

    def forget_role(self, library_id: uuid.UUID) -> None:
        self._roles.pop(library_id, None)
