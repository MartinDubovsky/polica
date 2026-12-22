"""Login, logout, profile, sessions, registration by invitation."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from polica.api.deps import (
    DB,
    SESSION_COOKIE,
    AppState,
    OptionalAuth,
    RequiredAuth,
    State,
    client_ip,
)
from polica.models import User
from polica.security.crypto import MAX_PASSWORD_LENGTH
from polica.services import auth as auth_service
from polica.services import libraries as library_service
from polica.services.context import Actor, Ctx
from polica.services.errors import NotFound

router = APIRouter(prefix="/auth", tags=["auth"])
invites = APIRouter(prefix="/invites", tags=["auth"])

Locale = Literal["sk", "en", "de", "es"]


class UserOut(BaseModel):
    id: uuid.UUID
    email: str
    display_name: str
    is_instance_admin: bool
    locale: str
    theme: str
    timezone: str
    email_notifications: bool


class SessionOut(BaseModel):
    user: UserOut
    csrf_token: str


class LoginIn(BaseModel):
    email: Annotated[str, Field(max_length=320)]
    password: Annotated[str, Field(max_length=MAX_PASSWORD_LENGTH)]


class ProfileIn(BaseModel):
    display_name: str | None = None
    locale: Locale | None = None
    theme: Literal["system", "light", "dark"] | None = None
    timezone: str | None = None
    email_notifications: bool | None = None


class PasswordIn(BaseModel):
    current_password: str
    new_password: str
    # also end connected apps (Claude) and calendar links
    disconnect: bool = False


class SessionInfo(BaseModel):
    id: uuid.UUID
    created_at: datetime
    last_seen_at: datetime
    user_agent: str | None
    current: bool


class RegisterIn(BaseModel):
    token: str
    email: str
    display_name: str
    password: str
    locale: Locale = "sk"


class InviteInfo(BaseModel):
    library_name: str
    role: str
    email: str | None


def user_out(user: User) -> UserOut:
    return UserOut.model_validate(user, from_attributes=True)


def start_session(
    request: Request, response: Response, db: Session, state: AppState, user: User
) -> SessionOut:
    new = auth_service.create_session(db, state.settings, user, request.headers.get("user-agent"))
    response.set_cookie(
        SESSION_COOKIE,
        new.token,
        max_age=state.settings.session_days * 86400,
        httponly=True,
        secure=bool(state.settings.cookie_secure),
        samesite="lax",
        path="/",
    )
    return SessionOut(user=user_out(user), csrf_token=new.session.csrf_token)


@router.post("/login", response_model=SessionOut)
def login(body: LoginIn, request: Request, response: Response, db: DB, state: State) -> SessionOut:
    user = auth_service.authenticate(
        db,
        state.login_guard,
        email=body.email,
        password=body.password,
        ip=client_ip(request, state),
    )
    return start_session(request, response, db, state, user)


@router.post("/logout", status_code=204)
def logout(auth: RequiredAuth, db: DB, response: Response) -> None:
    auth_service.end_session(db, auth.session.id, auth.user.id)
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/session", response_model=SessionOut | None)
def current_session(auth: OptionalAuth) -> SessionOut | None:
    if auth is None:
        return None
    return SessionOut(user=user_out(auth.user), csrf_token=auth.session.csrf_token)


@router.patch("/me", response_model=UserOut)
def update_me(body: ProfileIn, auth: RequiredAuth) -> UserOut:
    auth_service.update_profile(auth.user, **body.model_dump(exclude_unset=True))
    return user_out(auth.user)


@router.post("/password", status_code=204)
def change_password(body: PasswordIn, auth: RequiredAuth, db: DB) -> None:
    auth_service.change_password(
        db,
        auth.user,
        current=body.current_password,
        new=body.new_password,
        keep_session=auth.session.id,
        disconnect=body.disconnect,
    )


@router.get("/sessions", response_model=list[SessionInfo])
def sessions(auth: RequiredAuth, db: DB) -> list[SessionInfo]:
    return [
        SessionInfo(
            id=s.id,
            created_at=s.created_at,
            last_seen_at=s.last_seen_at,
            user_agent=s.user_agent,
            current=s.id == auth.session.id,
        )
        for s in auth_service.list_sessions(db, auth.user.id)
    ]


@router.delete("/sessions/{session_id}", status_code=204)
def end_session(session_id: uuid.UUID, auth: RequiredAuth, db: DB) -> None:
    auth_service.end_session(db, session_id, auth.user.id)


@router.post("/sessions/end-others", status_code=204)
def end_other_sessions(auth: RequiredAuth, db: DB) -> None:
    auth_service.end_other_sessions(db, auth.user.id, keep=auth.session.id)


@router.post("/register", response_model=SessionOut, status_code=201)
def register(
    body: RegisterIn, request: Request, response: Response, db: DB, state: State
) -> SessionOut:
    """Create an account with an invitation (open registration is disabled)."""
    anon = Ctx(db=db, actor=Actor(user_id=None))
    invite, _ = library_service.find_valid_invite(anon, body.token)
    if invite.email and invite.email.lower() != body.email.strip().lower():
        raise NotFound("invite not found or expired", code="invite_invalid")
    user = auth_service.create_user(
        db,
        email=body.email,
        display_name=body.display_name,
        password=body.password,
        locale=body.locale,
    )
    ctx = Ctx(db=db, actor=Actor(user_id=user.id))
    library_service.accept_invite(ctx, body.token)
    return start_session(request, response, db, state, user)


@invites.get("/{token}", response_model=InviteInfo)
def invite_info(token: str, db: DB) -> InviteInfo:
    anon = Ctx(db=db, actor=Actor(user_id=None))
    invite, library = library_service.find_valid_invite(anon, token)
    return InviteInfo(library_name=library.name, role=invite.role, email=invite.email)


@invites.post("/{token}/accept", status_code=204)
def accept_invite(token: str, auth: RequiredAuth, db: DB) -> None:
    ctx = Ctx(db=db, actor=Actor(user_id=auth.user.id))
    library_service.accept_invite(ctx, token)
