"""iCal export of finished readings and loan due dates, and secret feed links.

The feed URL carries a random token; only its SHA-256 hash is stored. A feed
works only while its user is still a member of the library, and creating a new
link replaces the old one.
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from polica.models import CalendarFeed, Creator, Person, Work, WorkContributor
from polica.security.crypto import hash_token, new_token
from polica.services import reading as reading_svc
from polica.services.context import Actor, Ctx, Role


@dataclass
class Event:
    uid: str
    day: date
    summary: str
    description: str = ""


def _escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def _fold(line: str) -> str:
    """Fold lines longer than 75 octets (RFC 5545 3.1) without splitting characters."""
    out: list[str] = []
    current = ""
    for ch in line:
        limit = 75 if not out else 74
        if len((current + ch).encode()) > limit:
            out.append(current)
            current = ch
        else:
            current += ch
    out.append(current)
    return "\r\n ".join(out)


def render(name: str, events: Iterable[Event]) -> str:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Polica//Home library//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{_escape(name)}",
    ]
    for e in events:
        lines += [
            "BEGIN:VEVENT",
            f"UID:{e.uid}",
            f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{e.day:%Y%m%d}",
            f"DTEND;VALUE=DATE:{e.day + timedelta(days=1):%Y%m%d}",
            f"SUMMARY:{_escape(e.summary)}",
            "TRANSP:TRANSPARENT",
        ]
        if e.description:
            lines.append(f"DESCRIPTION:{_escape(e.description)}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "".join(_fold(line) + "\r\n" for line in lines)


def _authors(ctx: Ctx, work_ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    names: dict[uuid.UUID, list[str]] = {}
    for wid, name in ctx.db.execute(
        select(WorkContributor.work_id, Creator.name)
        .join(Creator, Creator.id == WorkContributor.creator_id)
        .where(WorkContributor.work_id.in_(work_ids), WorkContributor.role == "author")
        .order_by(WorkContributor.position)
    ):
        names.setdefault(wid, []).append(name)
    return {k: ", ".join(v) for k, v in names.items()}


def events(ctx: Ctx, library_id: uuid.UUID) -> list[Event]:
    """Finished readings (with an exact date) and due dates of open loans."""
    ctx.require(library_id, Role.viewer)
    since = date.today() - timedelta(days=3 * 365)
    finished = [
        r
        for r in reading_svc.readings(ctx, library_id, start=since, status=["finished"], limit=5000)
        if r.finished_on is not None and r.finished_precision == "day"
    ]
    open_loans = [r for r in reading_svc.loans(ctx, library_id) if r.loan.due_on is not None]
    work_ids = {r.work_id for r in finished} | {r.work.id for r in open_loans}
    person_ids = {p.person_id for r in finished for p in r.participants} | {
        r.loan.person_id for r in open_loans
    }
    people = {p.id: p.name for p in ctx.db.scalars(select(Person).where(Person.id.in_(person_ids)))}
    authors = _authors(ctx, work_ids)
    rows = ctx.db.execute(select(Work.id, Work.title).where(Work.id.in_(work_ids))).all()
    titles: dict[uuid.UUID, str] = {row[0]: row[1] for row in rows}
    out: list[Event] = []
    for r in finished:
        who = ", ".join(people.get(p.person_id, "") for p in r.participants)
        by = authors.get(r.work_id)
        summary = f"📖 {titles[r.work_id]}" + (f" – {by}" if by else "")
        stars = f"{'✿' * r.rating}\n" if r.rating else ""
        day = r.finished_on
        assert day is not None
        out.append(Event(f"reading-{r.id}@polica", day, summary, f"{stars}{who}"))
    for row in open_loans:
        arrow = "↗" if row.loan.direction == "out" else "↙"
        person = people.get(row.loan.person_id, "")
        due = row.loan.due_on
        assert due is not None
        out.append(
            Event(
                f"loan-{row.loan.id}@polica",
                due,
                f"{arrow} {row.work.title} – {person}",
                row.loan.note or "",
            )
        )
    return out


# ---------------------------------------------------------------- feeds


def feed_of(ctx: Ctx, library_id: uuid.UUID) -> CalendarFeed | None:
    ctx.require(library_id, Role.viewer)
    return ctx.db.scalar(
        select(CalendarFeed).where(
            CalendarFeed.library_id == library_id, CalendarFeed.user_id == ctx.actor.user_id
        )
    )


def new_feed(ctx: Ctx, library_id: uuid.UUID) -> str:
    """Create the user's feed link for the library (replaces an older one)."""
    revoke_feed(ctx, library_id)
    token = new_token()
    ctx.db.add(
        CalendarFeed(library_id=library_id, user_id=ctx.actor.user_id, token_hash=hash_token(token))
    )
    ctx.db.flush()
    return token


def revoke_feed(ctx: Ctx, library_id: uuid.UUID) -> None:
    ctx.require(library_id, Role.viewer)
    ctx.db.execute(
        delete(CalendarFeed).where(
            CalendarFeed.library_id == library_id, CalendarFeed.user_id == ctx.actor.user_id
        )
    )


def revoke_all(db: Session, user_id: uuid.UUID) -> None:
    db.execute(delete(CalendarFeed).where(CalendarFeed.user_id == user_id))


def ctx_for_token(db: Session, token: str) -> tuple[Ctx, uuid.UUID] | None:
    """The context of a feed's user, or None for an unknown token."""
    if not token or len(token) > 100:
        return None
    feed = db.scalar(select(CalendarFeed).where(CalendarFeed.token_hash == hash_token(token)))
    if feed is None:
        return None
    return Ctx(db=db, actor=Actor(user_id=feed.user_id, source="ui")), feed.library_id
