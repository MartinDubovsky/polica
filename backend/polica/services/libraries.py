"""Libraries, memberships, invitations and people."""

import uuid
from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import select, update

from polica.db import utcnow
from polica.models import Invite, Item, Library, Membership, Person, User, Wish
from polica.security.crypto import hash_token, new_token
from polica.services import entities
from polica.services.context import Actor, Ctx, Role, role_at_least
from polica.services.entities import EntitySpec, count_where
from polica.services.errors import Conflict, Forbidden, InvalidInput, NotFound, Unauthorized

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
OptText = Annotated[str | None, StringConstraints(max_length=5000)]


# ---------------------------------------------------------------- people


class PersonCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["household", "contact"]
    name: Name
    is_organization: bool = False
    email: Annotated[str | None, StringConstraints(max_length=320)] = None
    phone: Annotated[str | None, StringConstraints(max_length=50)] = None
    note: OptText = None
    color: Annotated[str | None, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")] = None


class PersonUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["household", "contact"] | None = None
    name: Name | None = None
    is_organization: bool | None = None
    email: Annotated[str | None, StringConstraints(max_length=320)] = None
    phone: Annotated[str | None, StringConstraints(max_length=50)] = None
    note: OptText = None
    color: Annotated[str | None, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")] = None


def _person_in_use(ctx: Ctx, person: Person) -> list[tuple[str, int]]:
    return [
        ("wish", count_where(ctx.db, Wish, Wish.person_id == person.id)),
        ("item", count_where(ctx.db, Item, Item.gift_from_person_id == person.id)),
    ]


PERSON = entities.register(
    EntitySpec(
        name="person",
        model=Person,
        create_schema=PersonCreate,
        update_schema=PersonUpdate,
        in_use=_person_in_use,
    )
)


# ---------------------------------------------------------------- libraries


def create_library(ctx: Ctx, *, name: str, description: str | None = None) -> Library:
    user_id = _require_user(ctx)
    name = name.strip()
    if not name or len(name) > 200:
        raise InvalidInput("invalid name", field="name")
    user = ctx.db.get(User, user_id)
    assert user is not None
    library = Library(name=name, description=description, timezone=user.timezone)
    ctx.db.add(library)
    ctx.db.flush()
    ctx.db.add(Membership(library_id=library.id, user_id=user_id, role=Role.owner.value))
    ctx.db.flush()
    ctx.forget_role(library.id)
    _ensure_member_person(ctx, library.id, user)
    return library


def list_my_libraries(ctx: Ctx) -> list[tuple[Library, str]]:
    user_id = _require_user(ctx)
    rows = ctx.db.execute(
        select(Library, Membership.role)
        .join(Membership, Membership.library_id == Library.id)
        .where(Membership.user_id == user_id, Library.deleted_at.is_(None))
        .order_by(Library.name)
    ).all()
    return [(lib, role) for lib, role in rows]


def get_library(ctx: Ctx, library_id: uuid.UUID) -> tuple[Library, str]:
    role = ctx.require(library_id, Role.viewer)
    library = ctx.db.get(Library, library_id)
    assert library is not None
    return library, role


def update_library(
    ctx: Ctx,
    library_id: uuid.UUID,
    *,
    name: str | None = None,
    description: str | None = None,
    timezone: str | None = None,
) -> Library:
    ctx.require(library_id, Role.manager)
    library = ctx.db.get(Library, library_id)
    assert library is not None
    if name is not None:
        name = name.strip()
        if not name or len(name) > 200:
            raise InvalidInput("invalid name", field="name")
        library.name = name
    if description is not None:
        library.description = description or None
    if timezone is not None:
        from zoneinfo import available_timezones

        if timezone not in available_timezones():
            raise InvalidInput("unknown timezone", field="timezone")
        library.timezone = timezone
    return library


def delete_library(ctx: Ctx, library_id: uuid.UUID) -> None:
    ctx.require(library_id, Role.owner)
    library = ctx.db.get(Library, library_id)
    assert library is not None
    library.deleted_at = utcnow()
    ctx.forget_role(library_id)


# ---------------------------------------------------------------- members


@dataclass
class MemberRow:
    membership: Membership
    user: User


def list_members(ctx: Ctx, library_id: uuid.UUID) -> list[MemberRow]:
    ctx.require(library_id, Role.viewer)
    rows = ctx.db.execute(
        select(Membership, User)
        .join(User, User.id == Membership.user_id)
        .where(Membership.library_id == library_id)
        .order_by(User.display_name)
    ).all()
    return [MemberRow(m, u) for m, u in rows]


def _get_membership(ctx: Ctx, library_id: uuid.UUID, user_id: uuid.UUID) -> Membership:
    m = ctx.db.scalar(
        select(Membership).where(Membership.library_id == library_id, Membership.user_id == user_id)
    )
    if m is None:
        raise NotFound("member not found")
    return m


def _can_manage(actor_role: str, target_role: str) -> bool:
    """Owners manage everyone; managers manage editors and viewers."""
    if actor_role == Role.owner:
        return True
    return actor_role == Role.manager and not role_at_least(target_role, Role.manager)


def change_member_role(
    ctx: Ctx, library_id: uuid.UUID, user_id: uuid.UUID, role: Role
) -> Membership:
    actor_role = ctx.require(library_id, Role.manager)
    if role == Role.owner:
        raise InvalidInput("use ownership transfer", code="use_transfer")
    membership = _get_membership(ctx, library_id, user_id)
    if membership.role == Role.owner:
        raise Forbidden("cannot change owner role", code="owner_role")
    if not _can_manage(actor_role, membership.role) or not _can_manage(actor_role, role):
        raise Forbidden("insufficient role", required=Role.owner.value)
    membership.role = role.value
    ctx.forget_role(library_id)
    return membership


def remove_member(ctx: Ctx, library_id: uuid.UUID, user_id: uuid.UUID) -> None:
    actor_id = _require_user(ctx)
    membership = _get_membership(ctx, library_id, user_id) if ctx.role_in(library_id) else None
    if membership is None:
        raise NotFound("library not found")
    if user_id == actor_id:
        if membership.role == Role.owner:
            raise Conflict("owner cannot leave", code="owner_cannot_leave")
    else:
        actor_role = ctx.require(library_id, Role.manager)
        if not _can_manage(actor_role, membership.role):
            raise Forbidden("insufficient role", required=Role.owner.value)
    ctx.db.delete(membership)
    # nobody comes back (or lets others in) with an invitation they made themselves
    ctx.db.execute(
        update(Invite)
        .where(
            Invite.library_id == library_id,
            Invite.created_by == user_id,
            Invite.revoked_at.is_(None),
        )
        .values(revoked_at=utcnow())
    )
    ctx.forget_role(library_id)


def transfer_ownership(ctx: Ctx, library_id: uuid.UUID, new_owner_id: uuid.UUID) -> None:
    actor_id = _require_user(ctx)
    ctx.require(library_id, Role.owner)
    target = _get_membership(ctx, library_id, new_owner_id)
    current = _get_membership(ctx, library_id, actor_id)
    target.role = Role.owner.value
    current.role = Role.manager.value
    ctx.forget_role(library_id)


def my_person(ctx: Ctx, library_id: uuid.UUID) -> Person | None:
    """The household person linked to the signed-in user in this library."""
    ctx.require(library_id, Role.viewer)
    return ctx.db.scalar(
        select(Person).where(
            Person.library_id == library_id,
            Person.user_id == ctx.actor.user_id,
            Person.deleted_at.is_(None),
        )
    )


def _ensure_member_person(ctx: Ctx, library_id: uuid.UUID, user: User) -> None:
    """Every member gets a household person (for readings, loans…), created by the system
    so that it works for any role, attributed to the member in history."""
    exists = ctx.db.scalar(
        select(Person.id).where(
            Person.library_id == library_id, Person.user_id == user.id, Person.deleted_at.is_(None)
        )
    )
    if exists:
        return
    system = Ctx(
        db=ctx.db,
        actor=Actor(user_id=user.id, source="system", system=True),
        group_id=ctx.group_id,
    )
    person = entities.create(
        system, PERSON, library_id, {"kind": "household", "name": user.display_name}
    )
    person.user_id = user.id


# ---------------------------------------------------------------- invites

INVITE_DAYS = 14


@dataclass
class NewInvite:
    token: str
    invite: Invite


def create_invite(
    ctx: Ctx,
    library_id: uuid.UUID,
    *,
    role: Role,
    email: str | None = None,
    days: int = INVITE_DAYS,
) -> NewInvite:
    actor_role = ctx.require(library_id, Role.manager)
    if role == Role.owner or not _can_manage(actor_role, role):
        raise Forbidden("cannot invite with this role", code="invite_role")
    token = new_token()
    invite = Invite(
        library_id=library_id,
        token_hash=hash_token(token),
        role=role.value,
        email=email,
        created_by=ctx.actor.user_id,
        expires_at=utcnow() + timedelta(days=max(1, min(days, 90))),
    )
    ctx.db.add(invite)
    ctx.db.flush()
    return NewInvite(token=token, invite=invite)


def list_invites(ctx: Ctx, library_id: uuid.UUID) -> list[Invite]:
    ctx.require(library_id, Role.manager)
    return list(
        ctx.db.scalars(
            select(Invite)
            .where(Invite.library_id == library_id, Invite.revoked_at.is_(None))
            .order_by(Invite.created_at.desc())
        )
    )


def revoke_invite(ctx: Ctx, library_id: uuid.UUID, invite_id: uuid.UUID) -> None:
    ctx.require(library_id, Role.manager)
    invite = ctx.db.get(Invite, invite_id)
    if invite is None or invite.library_id != library_id:
        raise NotFound("invite not found")
    invite.revoked_at = utcnow()


def find_valid_invite(ctx: Ctx, token: str) -> tuple[Invite, Library]:
    invite = ctx.db.scalar(select(Invite).where(Invite.token_hash == hash_token(token)))
    if (
        invite is None
        or invite.revoked_at is not None
        or invite.expires_at <= utcnow()
        or invite.uses >= invite.max_uses
    ):
        raise NotFound("invite not found or expired", code="invite_invalid")
    library = ctx.db.get(Library, invite.library_id)
    if library is None or library.deleted_at is not None:
        raise NotFound("invite not found or expired", code="invite_invalid")
    return invite, library


def accept_invite(ctx: Ctx, token: str) -> Library:
    user_id = _require_user(ctx)
    invite, library = find_valid_invite(ctx, token)
    user = ctx.db.get(User, user_id)
    assert user is not None
    if invite.email and invite.email.lower() != user.email:
        raise Forbidden("invite is for another email", code="invite_email")
    if ctx.role_in(library.id) is None:
        ctx.db.add(Membership(library_id=library.id, user_id=user_id, role=invite.role))
        ctx.db.flush()
        ctx.forget_role(library.id)
        _ensure_member_person(ctx, library.id, user)
    # counted in the database: of two people using the last place only one gets in
    taken = ctx.db.execute(
        update(Invite)
        .where(Invite.id == invite.id, Invite.uses < Invite.max_uses)
        .values(uses=Invite.uses + 1)
        .execution_options(synchronize_session=False)
    )
    if taken.rowcount != 1:  # type: ignore[attr-defined]
        raise NotFound("invite not found or expired", code="invite_invalid")
    return library


def _require_user(ctx: Ctx) -> uuid.UUID:
    if ctx.actor.user_id is None:
        raise Unauthorized("login required")
    return ctx.actor.user_id
