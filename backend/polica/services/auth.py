"""Accounts, login and sessions."""

import contextlib
import re
import secrets
import threading
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import timedelta

from email_validator import EmailNotValidError, validate_email
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from polica.config import Settings
from polica.db import utcnow
from polica.models import User, UserSession
from polica.security.crypto import (
    MAX_PASSWORD_LENGTH,
    MIN_PASSWORD_LENGTH,
    hash_password,
    hash_token,
    needs_rehash,
    new_token,
    tokens_equal,
    verify_password,
)
from polica.security.ratelimit import SlidingWindowLimiter
from polica.services import calendar, oauth
from polica.services.errors import (
    Conflict,
    Forbidden,
    InvalidInput,
    NotFound,
    RateLimited,
    Unauthorized,
)

SUPPORTED_LOCALES = ("sk", "en", "de", "es")
SUPPORTED_THEMES = ("system", "light", "dark")
_CODE_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I
_TOUCH_INTERVAL = timedelta(minutes=5)


class LoginGuard:
    """Blocks an account or client IP after repeated failed logins."""

    def __init__(self, settings: Settings) -> None:
        window = settings.login_lockout_minutes * 60
        self.by_account = SlidingWindowLimiter(settings.login_max_failures, window)
        self.by_ip = SlidingWindowLimiter(settings.login_max_failures * 4, window)

    def check_ip(self, ip: str) -> None:
        if self.by_ip.is_blocked(ip):
            raise RateLimited("too many failed logins")

    def check(self, email: str, ip: str) -> None:
        if self.by_account.is_blocked(email) or self.by_ip.is_blocked(ip):
            raise RateLimited("too many failed logins")

    def failed(self, email: str, ip: str) -> None:
        self.by_account.hit(email)
        self.by_ip.hit(ip)

    def succeeded(self, email: str) -> None:
        self.by_account.reset(email)


def normalize_email(email: str) -> str:
    try:
        return validate_email(email.strip(), check_deliverability=False).normalized.lower()
    except EmailNotValidError as exc:
        raise InvalidInput("invalid email", field="email", code="invalid_email") from exc


def check_password_policy(password: str, *, email: str = "") -> None:
    if len(password) < MIN_PASSWORD_LENGTH:
        raise InvalidInput(
            "password too short",
            field="password",
            code="password_too_short",
            min_length=MIN_PASSWORD_LENGTH,
        )
    if len(password) > MAX_PASSWORD_LENGTH:
        raise InvalidInput("password too long", field="password", code="password_too_long")
    if email and password.strip().lower() == email.lower():
        raise InvalidInput("password equals email", field="password", code="password_weak")


def needs_setup(db: Session) -> bool:
    return not db.scalar(select(func.count()).select_from(User))


def create_user(
    db: Session,
    *,
    email: str,
    display_name: str,
    password: str,
    locale: str = "sk",
    is_instance_admin: bool = False,
) -> User:
    email = normalize_email(email)
    check_password_policy(password, email=email)
    display_name = display_name.strip()
    if not display_name or len(display_name) > 200:
        raise InvalidInput("invalid name", field="display_name")
    if locale not in SUPPORTED_LOCALES:
        locale = "sk"
    if db.scalar(select(User.id).where(User.email == email)):
        raise Conflict("email already registered", code="email_taken")
    user = User(
        email=email,
        display_name=display_name,
        password_hash=hash_password(password),
        locale=locale,
        is_instance_admin=is_instance_admin,
        password_changed_at=utcnow(),
    )
    db.add(user)
    db.flush()
    return user


class FirstRun:
    """The first account becomes the instance administrator, so creating it takes a
    one-time code from the server log: a fresh instance may already be public."""

    def __init__(self, code: str | None = None) -> None:
        self.code = code or "-".join(
            "".join(secrets.choice(_CODE_CHARS) for _ in range(4)) for _ in range(3)
        )
        self._lock = threading.Lock()

    @contextlib.contextmanager
    def claim(self, code: str) -> Iterator[None]:
        """One at a time: the second of two simultaneous attempts finds an account."""
        with self._lock:
            if not tokens_equal(_plain(code), _plain(self.code)):
                raise Forbidden("wrong setup code", code="setup_code_invalid")
            yield


def _plain(code: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", code.upper())


def setup_first_user(
    db: Session, *, email: str, display_name: str, password: str, locale: str = "sk"
) -> User:
    """First run: the first account becomes the instance administrator."""
    if not needs_setup(db):
        raise Conflict("already set up", code="already_set_up")
    return create_user(
        db,
        email=email,
        display_name=display_name,
        password=password,
        locale=locale,
        is_instance_admin=True,
    )


def authenticate(db: Session, guard: LoginGuard, *, email: str, password: str, ip: str) -> User:
    guard.check_ip(ip)
    key = email.strip().lower()
    guard.check(key, ip)
    user = db.scalar(select(User).where(User.email == key))
    ok = verify_password(user.password_hash if user else None, password)
    if not user or not ok or user.is_disabled:
        guard.failed(key, ip)
        raise Unauthorized("invalid credentials", code="invalid_credentials")
    guard.succeeded(key)
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
    return user


@dataclass
class NewSession:
    token: str
    session: UserSession


def create_session(
    db: Session, settings: Settings, user: User, user_agent: str | None
) -> NewSession:
    now = utcnow()
    token = new_token()
    session = UserSession(
        user_id=user.id,
        token_hash=hash_token(token),
        csrf_token=new_token(),
        created_at=now,
        last_seen_at=now,
        expires_at=now + timedelta(days=settings.session_days),
        user_agent=(user_agent or "")[:300] or None,
    )
    db.add(session)
    db.flush()
    return NewSession(token=token, session=session)


def resolve_session(db: Session, settings: Settings, token: str) -> tuple[UserSession, User] | None:
    session = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(token)))
    if session is None:
        return None
    now = utcnow()
    if session.expires_at <= now:
        db.delete(session)
        return None
    user = db.get(User, session.user_id)
    if user is None or user.is_disabled:
        return None
    if now - session.last_seen_at > _TOUCH_INTERVAL:
        session.last_seen_at = now
        # Sliding expiration.
        session.expires_at = now + timedelta(days=settings.session_days)
    return session, user


def end_session(db: Session, session_id: uuid.UUID, user_id: uuid.UUID) -> None:
    db.execute(
        delete(UserSession).where(UserSession.id == session_id, UserSession.user_id == user_id)
    )


def end_other_sessions(db: Session, user_id: uuid.UUID, keep: uuid.UUID | None) -> None:
    stmt = delete(UserSession).where(UserSession.user_id == user_id)
    if keep is not None:
        stmt = stmt.where(UserSession.id != keep)
    db.execute(stmt)


def list_sessions(db: Session, user_id: uuid.UUID) -> list[UserSession]:
    return list(
        db.scalars(
            select(UserSession)
            .where(UserSession.user_id == user_id)
            .order_by(UserSession.last_seen_at.desc())
        )
    )


def change_password(
    db: Session,
    user: User,
    *,
    current: str,
    new: str,
    keep_session: uuid.UUID | None,
    disconnect: bool = False,
) -> None:
    """Ends the other sessions; ``disconnect`` also ends connected apps and feeds."""
    if not verify_password(user.password_hash, current):
        raise Unauthorized("invalid credentials", code="invalid_credentials")
    check_password_policy(new, email=user.email)
    user.password_hash = hash_password(new)
    user.password_changed_at = utcnow()
    end_other_sessions(db, user.id, keep_session)
    if disconnect:
        oauth.revoke_all(db, user.id)
        calendar.revoke_all(db, user.id)


def reset_password(db: Session, email: str) -> str:
    """For whoever runs the server: a new random password; every session ends."""
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None:
        raise NotFound("no account with this email")
    password = secrets.token_urlsafe(12)
    user.password_hash = hash_password(password)
    user.password_changed_at = utcnow()
    end_other_sessions(db, user.id, None)
    return password


def update_profile(
    user: User,
    *,
    display_name: str | None = None,
    locale: str | None = None,
    theme: str | None = None,
    timezone: str | None = None,
    email_notifications: bool | None = None,
) -> User:
    if email_notifications is not None:
        user.email_notifications = email_notifications
    if display_name is not None:
        display_name = display_name.strip()
        if not display_name or len(display_name) > 200:
            raise InvalidInput("invalid name", field="display_name")
        user.display_name = display_name
    if locale is not None:
        if locale not in SUPPORTED_LOCALES:
            raise InvalidInput("unsupported locale", field="locale")
        user.locale = locale
    if theme is not None:
        if theme not in SUPPORTED_THEMES:
            raise InvalidInput("unsupported theme", field="theme")
        user.theme = theme
    if timezone is not None:
        from zoneinfo import available_timezones

        if timezone not in available_timezones():
            raise InvalidInput("unknown timezone", field="timezone")
        user.timezone = timezone
    return user
