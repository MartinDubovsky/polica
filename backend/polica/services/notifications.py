"""Notifications: what needs a user's attention, across all their libraries.

They are computed when asked for (nothing is stored for the in-app list):

* loans due within a week or overdue (every member sees them in the app;
  by email only members who can edit loans, editor and up),
* change sets waiting for approval (managers and owners),
* a failed backup or an unavailable backup target (instance administrators).

The email digest sends each item once: the keys of reported items are kept in
``notifications_sent``. A loan is reported once before its due date and once
when it becomes overdue; a later change of the due date reports it again.
"""

import logging
import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from polica import backups, mailer
from polica.config import Settings
from polica.db import utcnow
from polica.models import ChangeSet, Library, Membership, NotificationSent, Person, User
from polica.services import mail_texts, reading
from polica.services.context import Actor, Ctx, Role, role_at_least
from polica.services.proposals import UNDECIDED

log = logging.getLogger(__name__)

Kind = Literal["loan_due", "loan_overdue", "proposals", "backup_failed", "backup_unavailable"]
KEEP_SENT_DAYS = 400


@dataclass(frozen=True)
class Notice:
    key: str
    kind: Kind
    path: str
    """Where the app shows it (a path of the web app)."""
    library_id: uuid.UUID | None = None
    library_name: str | None = None
    title: str | None = None
    person: str | None = None
    direction: str | None = None
    due_on: date | None = None
    count: int = 0
    at: datetime | None = None
    detail: str | None = None


def _libraries(db: Session, user: User) -> list[tuple[Library, str]]:
    stmt = (
        select(Library, Membership.role)
        .join(Membership, Membership.library_id == Library.id)
        .where(Membership.user_id == user.id, Library.deleted_at.is_(None))
        .order_by(Library.name)
    )
    return [(lib, str(role)) for lib, role in db.execute(stmt)]


def _loans(ctx: Ctx, lib: Library, today: date) -> list[Notice]:
    rows = reading.reminders(ctx, lib.id)
    people = select(Person.id, Person.name).where(Person.id.in_({r.loan.person_id for r in rows}))
    names: dict[uuid.UUID, str] = dict(ctx.db.execute(people).all())
    out = []
    for r in rows:
        due = r.loan.due_on
        if due is None:
            continue
        kind: Kind = "loan_overdue" if due < today else "loan_due"
        out.append(
            Notice(
                key=f"{kind}:{r.loan.id}:{due.isoformat()}",
                kind=kind,
                path=f"/l/{lib.id}/works/{r.work.id}",
                library_id=lib.id,
                library_name=lib.name,
                title=r.work.title,
                person=names.get(r.loan.person_id),
                direction=r.loan.direction,
                due_on=due,
            )
        )
    out.sort(key=lambda n: n.due_on or today)
    return out


def _proposals(ctx: Ctx, lib: Library) -> list[Notice]:
    sets = ctx.db.scalars(
        select(ChangeSet)
        .where(ChangeSet.library_id == lib.id, ChangeSet.status.in_(("pending", "partial")))
        .order_by(ChangeSet.created_at.desc())
        .limit(50)
    )
    out = []
    for cs in sets:
        open_changes = sum(1 for c in cs.changes if c.status in UNDECIDED)
        if not open_changes:
            continue
        out.append(
            Notice(
                key=f"proposals:{cs.id}",
                kind="proposals",
                path=f"/l/{lib.id}/proposals/{cs.id}",
                library_id=lib.id,
                library_name=lib.name,
                title=cs.title,
                person=cs.client_name,
                count=open_changes,
                at=cs.created_at,
            )
        )
    return out


def _backups(settings: Settings) -> list[Notice]:
    status = backups.read_status(settings)
    error = status.get("last_error")
    if isinstance(error, str) and error:
        attempt = status.get("last_attempt")
        at = datetime.fromisoformat(attempt) if isinstance(attempt, str) else None
        return [
            Notice(
                key=f"backup_failed:{attempt}",
                kind="backup_failed",
                path="/admin",
                at=at,
                detail=error,
            )
        ]
    if settings.backup_enabled and not settings.backup_dir.is_dir():
        today = utcnow().date().isoformat()
        return [
            Notice(
                key=f"backup_unavailable:{today}",
                kind="backup_unavailable",
                path="/admin",
                detail=str(settings.backup_dir),
            )
        ]
    return []


def for_user(
    db: Session, settings: Settings, user: User, *, email: bool = False, today: date | None = None
) -> list[Notice]:
    """Everything that needs this user's attention now. With ``email``, only what
    the email digest reports (loans only to members who can edit them)."""
    today = today or date.today()
    ctx = Ctx(db=db, actor=Actor(user_id=user.id, source="system"))
    out: list[Notice] = []
    if user.is_instance_admin:
        out += _backups(settings)
    for lib, role in _libraries(db, user):
        if role_at_least(role, Role.manager):
            out += _proposals(ctx, lib)
        if not email or role_at_least(role, Role.editor):
            out += _loans(ctx, lib, today)
    return out


# --- email ---------------------------------------------------------------------------


def _sent_keys(db: Session, user: User) -> set[str]:
    return set(db.scalars(select(NotificationSent.key).where(NotificationSent.user_id == user.id)))


def send_digests(
    db: Session,
    settings: Settings,
    *,
    kinds: Iterable[Kind] | None = None,
    send: Callable[[Settings, str, str, str], None] = mailer.send,
) -> int:
    """Email each user the items not reported yet. Returns the number of emails.

    Commits after each email, so the database is not locked while the SMTP
    server answers. A failed email leaves its items unreported, so they are
    tried again next time.
    """
    if not mailer.configured(settings):
        return 0
    only = set(kinds) if kinds is not None else None
    users = list(
        db.scalars(
            select(User).where(User.is_disabled.is_(False), User.email_notifications.is_(True))
        )
    )
    sent = 0
    now = utcnow()
    for user in users:
        notices = [
            n for n in for_user(db, settings, user, email=True) if only is None or n.kind in only
        ]
        done = _sent_keys(db, user)
        new = [n for n in notices if n.key not in done]
        if not new:
            continue
        subject, text = mail_texts.digest(user, new, settings.public_url)
        try:
            send(settings, user.email, subject, text)
        except mailer.MailError:
            continue
        db.add_all(NotificationSent(user_id=user.id, key=n.key, sent_at=now) for n in new)
        db.commit()
        sent += 1
    db.execute(
        delete(NotificationSent).where(
            NotificationSent.sent_at < now - timedelta(days=KEEP_SENT_DAYS)
        )
    )
    db.commit()
    if sent:
        log.info("notification emails sent", extra={"emails": sent})
    return sent
