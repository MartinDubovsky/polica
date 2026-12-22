"""Request dependencies: database unit of work, current user, service context."""

import logging
import threading
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from polica.config import Settings
from polica.db import Database
from polica.filejobs import FileWorker
from polica.metadata.service import MetadataService
from polica.models import User, UserSession
from polica.secret_box import SecretBox
from polica.security.crypto import tokens_equal
from polica.services import auth as auth_service
from polica.services.auth import FirstRun, LoginGuard
from polica.services.context import Actor, Ctx
from polica.services.errors import Forbidden, Unauthorized

log = logging.getLogger(__name__)

SESSION_COOKIE = "polica_session"
CSRF_HEADER = "X-CSRF-Token"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


@dataclass
class AppState:
    settings: Settings
    database: Database
    login_guard: LoginGuard
    metadata: MetadataService
    mcp_active: bool = False
    box: SecretBox | None = None
    # builds the catalogue service from the settings in force (environment + UI)
    make_metadata: Callable[[Settings], MetadataService] | None = None
    files: FileWorker | None = None
    first_run: FirstRun = field(default_factory=FirstRun)
    proxy_hint_given: bool = False
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def reload_metadata(self, db: Session) -> None:
        """Use the integration settings just saved, without a restart."""
        from polica.services import integrations

        if self.box is None or self.make_metadata is None:
            return
        with self._lock:
            old = self.metadata
            self.metadata = self.make_metadata(integrations.effective(self.settings, db, self.box))
        if old.http is not self.metadata.http:
            # requests still running on the old client get a minute to finish
            timer = threading.Timer(60, old.http.close)
            timer.daemon = True
            timer.start()


def get_state(request: Request) -> AppState:
    state: AppState = request.app.state.polica
    return state


State = Annotated[AppState, Depends(get_state)]


def get_db(state: State) -> Iterator[Session]:
    """One transaction per request: committed when the handler succeeds."""
    with state.database.session_factory() as session:
        try:
            yield session
            session.commit()
        except BaseException:
            session.rollback()
            raise


DB = Annotated[Session, Depends(get_db, scope="function")]


@dataclass
class Auth:
    user: User
    session: UserSession


def _current(request: Request, db: Session, state: AppState) -> Auth | None:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    found = auth_service.resolve_session(db, state.settings, token)
    if found is None:
        return None
    session, user = found
    if request.method not in SAFE_METHODS:
        header = request.headers.get(CSRF_HEADER, "")
        if not header or not tokens_equal(header, session.csrf_token):
            raise Forbidden("missing or invalid CSRF token", code="csrf")
    return Auth(user=user, session=session)


def optional_auth(request: Request, db: DB, state: State) -> Auth | None:
    return _current(request, db, state)


def require_auth(request: Request, db: DB, state: State) -> Auth:
    auth = _current(request, db, state)
    if auth is None:
        raise Unauthorized("login required")
    return auth


OptionalAuth = Annotated[Auth | None, Depends(optional_auth)]
RequiredAuth = Annotated[Auth, Depends(require_auth)]


def get_ctx(db: DB, auth: RequiredAuth) -> Ctx:
    return Ctx(
        db=db,
        actor=Actor(
            user_id=auth.user.id, source="ui", is_instance_admin=auth.user.is_instance_admin
        ),
    )


CtxDep = Annotated[Ctx, Depends(get_ctx)]


def client_ip(request: Request, state: AppState) -> str:
    """The visitor's address: from the proxy's header only when one is configured."""
    if name := state.settings.client_ip_header:
        # the last address is the one the trusted proxy added itself
        value = request.headers.get(name, "").split(",")[-1].strip()
        if value:
            return value[:64]
    elif "cf-connecting-ip" in request.headers and not state.proxy_hint_given:
        state.proxy_hint_given = True
        log.warning(
            "behind Cloudflare set POLICA_CLIENT_IP_HEADER=CF-Connecting-IP; until then all "
            "visitors share one limit of failed logins"
        )
    return request.client.host if request.client else "unknown"


LibraryId = Annotated[uuid.UUID, "library id"]
