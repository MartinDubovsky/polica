"""Libraries, members and invitations."""

import uuid
from datetime import datetime

from fastapi import APIRouter
from pydantic import BaseModel, Field

from polica import mailer
from polica.api.deps import CtxDep, State
from polica.models import User
from polica.services import libraries as svc
from polica.services import mail_texts
from polica.services.context import Role

router = APIRouter(prefix="/libraries", tags=["libraries"])


class LibraryOut(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    timezone: str
    role: str


class LibraryIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)


class LibraryPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=5000)
    timezone: str | None = None


class MemberOut(BaseModel):
    user_id: uuid.UUID
    display_name: str
    email: str
    role: str
    joined_at: datetime


class RoleIn(BaseModel):
    role: Role


class TransferIn(BaseModel):
    user_id: uuid.UUID


class InviteIn(BaseModel):
    role: Role = Role.viewer
    email: str | None = Field(default=None, max_length=320)
    days: int = Field(default=svc.INVITE_DAYS, ge=1, le=90)


class InviteOut(BaseModel):
    id: uuid.UUID
    role: str
    email: str | None
    expires_at: datetime
    uses: int
    max_uses: int


class NewInviteOut(InviteOut):
    token: str
    url: str
    emailed: bool = False
    """True when the link was sent to the invite's email address."""


def _out(lib: object, role: str) -> LibraryOut:
    return LibraryOut.model_validate({**vars(lib), "role": role})


@router.get("", response_model=list[LibraryOut])
def my_libraries(ctx: CtxDep) -> list[LibraryOut]:
    return [_out(lib, role) for lib, role in svc.list_my_libraries(ctx)]


@router.post("", response_model=LibraryOut, status_code=201)
def create_library(body: LibraryIn, ctx: CtxDep) -> LibraryOut:
    lib = svc.create_library(ctx, name=body.name, description=body.description)
    return _out(lib, Role.owner.value)


@router.get("/{library_id}", response_model=LibraryOut)
def get_library(library_id: uuid.UUID, ctx: CtxDep) -> LibraryOut:
    lib, role = svc.get_library(ctx, library_id)
    return _out(lib, role)


@router.patch("/{library_id}", response_model=LibraryOut)
def update_library(library_id: uuid.UUID, body: LibraryPatch, ctx: CtxDep) -> LibraryOut:
    lib = svc.update_library(ctx, library_id, **body.model_dump(exclude_unset=True))
    return _out(lib, ctx.require(library_id))


@router.delete("/{library_id}", status_code=204)
def delete_library(library_id: uuid.UUID, ctx: CtxDep) -> None:
    svc.delete_library(ctx, library_id)


@router.get("/{library_id}/members", response_model=list[MemberOut])
def members(library_id: uuid.UUID, ctx: CtxDep) -> list[MemberOut]:
    return [
        MemberOut(
            user_id=r.user.id,
            display_name=r.user.display_name,
            email=r.user.email,
            role=r.membership.role,
            joined_at=r.membership.created_at,
        )
        for r in svc.list_members(ctx, library_id)
    ]


@router.put("/{library_id}/members/{user_id}/role", status_code=204)
def change_role(library_id: uuid.UUID, user_id: uuid.UUID, body: RoleIn, ctx: CtxDep) -> None:
    svc.change_member_role(ctx, library_id, user_id, body.role)


@router.delete("/{library_id}/members/{user_id}", status_code=204)
def remove_member(library_id: uuid.UUID, user_id: uuid.UUID, ctx: CtxDep) -> None:
    svc.remove_member(ctx, library_id, user_id)


@router.post("/{library_id}/transfer-ownership", status_code=204)
def transfer(library_id: uuid.UUID, body: TransferIn, ctx: CtxDep) -> None:
    svc.transfer_ownership(ctx, library_id, body.user_id)


@router.get("/{library_id}/invites", response_model=list[InviteOut])
def list_invites(library_id: uuid.UUID, ctx: CtxDep) -> list[InviteOut]:
    return [
        InviteOut.model_validate(i, from_attributes=True) for i in svc.list_invites(ctx, library_id)
    ]


@router.post("/{library_id}/invites", response_model=NewInviteOut, status_code=201)
def create_invite(library_id: uuid.UUID, body: InviteIn, ctx: CtxDep, state: State) -> NewInviteOut:
    new = svc.create_invite(ctx, library_id, role=body.role, email=body.email, days=body.days)
    base = InviteOut.model_validate(new.invite, from_attributes=True)
    url = f"{state.settings.public_url}/invite/{new.token}"
    emailed = False
    if new.invite.email and mailer.configured(state.settings):
        lib, _ = svc.get_library(ctx, library_id)
        inviter = ctx.db.get(User, ctx.actor.user_id)
        subject, text = mail_texts.invite(
            inviter.locale if inviter else "en",
            inviter.display_name if inviter else "Polica",
            lib.name,
            url,
            new.invite.expires_at.date(),
        )
        try:
            mailer.send(state.settings, new.invite.email, subject, text)
            emailed = True
        except mailer.MailError:
            emailed = False
    return NewInviteOut(**base.model_dump(), token=new.token, url=url, emailed=emailed)


@router.delete("/{library_id}/invites/{invite_id}", status_code=204)
def revoke_invite(library_id: uuid.UUID, invite_id: uuid.UUID, ctx: CtxDep) -> None:
    svc.revoke_invite(ctx, library_id, invite_id)
