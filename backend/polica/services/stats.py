"""Statistics of a library and of its readers (plan 5.9).

Both views take the same filter tree as the library, so "statistics of what I
see" is one click away. Library counts are SQL aggregates over the filtered
works; reading statistics are computed in Python because a household has at
most a few thousand readings and the dates have a precision (a reading known
only by its year counts in that year, not in a month).
"""

import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sqlalchemy import ColumnElement, Select, and_, distinct, func, select

from polica.models import (
    Bookcase,
    Creator,
    Edition,
    EditionWork,
    Item,
    Loan,
    Person,
    Reading,
    ReadingParticipant,
    Room,
    Shelf,
    Work,
    WorkContributor,
    WorkGenre,
    WorkSubject,
)
from polica.services.context import Ctx, Role
from polica.services.filters import Group, compile_filter

TOP = 12


@dataclass
class Count:
    key: str | None  # a code (format, language…), an id, a period ("2026", "2026-03") or None
    label: str | None
    count: int


@dataclass
class LoanStats:
    active_out: int
    active_in: int
    overdue: int
    lent_per_year: list[Count]


@dataclass
class LibraryStats:
    works: int
    editions: int
    physical_items: int
    digital_items: int
    creators: int
    pages: int  # pages of the printed editions owned (one per edition)
    formats: list[Count]  # works per format of their editions
    languages: list[Count]  # works per language of their editions
    audiences: list[Count]
    genres: list[Count]
    subjects: list[Count]  # top topics
    authors: list[Count]  # top authors by works
    rooms: list[Count]  # physical copies per room (key None = not placed)
    decades: list[Count]  # works by decade of first publication
    added: list[Count]  # copies added per month ("YYYY-MM"), by acquisition date
    loans: LoanStats


def _works(ctx: Ctx, library_id: uuid.UUID, group: Group | None) -> Select[Any]:
    return select(Work.id).where(
        Work.library_id == library_id,
        Work.deleted_at.is_(None),
        compile_filter(ctx, library_id, group),
    )


def _counts(rows: Any, label: dict[Any, str] | None = None) -> list[Count]:
    out = [
        Count(str(k) if k is not None else None, (label or {}).get(k, None), int(n))
        for k, n in rows
    ]
    return sorted(out, key=lambda c: (-c.count, c.key or ""))


def library(ctx: Ctx, library_id: uuid.UUID, group: Group | None = None) -> LibraryStats:
    ctx.require(library_id, Role.viewer)
    db = ctx.db
    works = _works(ctx, library_id, group).scalar_subquery()
    in_works = Work.id.in_(works)
    live_edition = and_(Edition.deleted_at.is_(None), EditionWork.work_id.in_(works))
    editions = (
        select(Edition.id)
        .join(EditionWork, EditionWork.edition_id == Edition.id)
        .where(live_edition)
    ).scalar_subquery()
    live_item = and_(Item.deleted_at.is_(None), Item.edition_id.in_(editions))

    def scalar(stmt: Any) -> int:
        return int(db.scalar(stmt) or 0)

    def by_edition(column: Any) -> list[Count]:
        rows = db.execute(
            select(column, func.count(distinct(EditionWork.work_id)))
            .join(EditionWork, EditionWork.edition_id == Edition.id)
            .where(live_edition)
            .group_by(column)
        )
        return _counts(rows)

    kinds = dict(
        db.execute(select(Item.kind, func.count()).where(live_item).group_by(Item.kind)).all()
    )
    authors = db.execute(
        select(Creator.id, Creator.name, func.count(distinct(WorkContributor.work_id)))
        .join(WorkContributor, WorkContributor.creator_id == Creator.id)
        .where(
            WorkContributor.work_id.in_(works),
            WorkContributor.role == "author",
            Creator.deleted_at.is_(None),
        )
        .group_by(Creator.id, Creator.name)
        .order_by(func.count(distinct(WorkContributor.work_id)).desc(), Creator.name_key)
        .limit(TOP)
    ).all()
    genres = db.execute(
        select(WorkGenre.genre, func.count())
        .where(WorkGenre.work_id.in_(works))
        .group_by(WorkGenre.genre)
        .order_by(func.count().desc(), WorkGenre.genre)
    ).all()
    subjects = db.execute(
        select(WorkSubject.name, func.count())
        .where(WorkSubject.work_id.in_(works))
        .group_by(WorkSubject.name)
        .order_by(func.count().desc(), WorkSubject.name)
        .limit(TOP)
    ).all()
    room_rows = db.execute(
        select(Room.id, Room.name, func.count(Item.id))
        .select_from(Item)
        .outerjoin(Shelf, and_(Shelf.id == Item.shelf_id, Shelf.deleted_at.is_(None)))
        .outerjoin(Bookcase, and_(Bookcase.id == Shelf.bookcase_id, Bookcase.deleted_at.is_(None)))
        .outerjoin(Room, and_(Room.id == Bookcase.room_id, Room.deleted_at.is_(None)))
        .where(live_item, Item.kind == "physical")
        .group_by(Room.id, Room.name)
    ).all()
    decade = (Work.first_published_year // 10) * 10
    decades = db.execute(
        select(decade, func.count())
        .where(in_works, Work.first_published_year.is_not(None))
        .group_by(decade)
        .order_by(decade)
    ).all()
    acquired = func.coalesce(Item.acquired_on, func.date(Item.created_at))
    month = func.substr(acquired, 1, 7)
    added = db.execute(
        select(month, func.count()).where(live_item).group_by(month).order_by(month)
    ).all()
    pages = scalar(
        select(func.sum(Edition.page_count)).where(
            Edition.id.in_(select(Item.edition_id).where(live_item)),
            Edition.format != "audiobook",
        )
    )

    loan_items = select(Item.id).where(live_item).scalar_subquery()
    open_loan = and_(
        Loan.library_id == library_id,
        Loan.deleted_at.is_(None),
        Loan.returned_on.is_(None),
        Loan.item_id.in_(loan_items),
    )
    lent_year = func.substr(Loan.lent_on, 1, 4)
    loans = LoanStats(
        active_out=scalar(select(func.count()).where(open_loan, Loan.direction == "out")),
        active_in=scalar(select(func.count()).where(open_loan, Loan.direction == "in")),
        overdue=scalar(select(func.count()).where(open_loan, Loan.due_on < date.today())),
        lent_per_year=[
            Count(str(y), None, int(n))
            for y, n in db.execute(
                select(lent_year, func.count())
                .where(
                    Loan.library_id == library_id,
                    Loan.deleted_at.is_(None),
                    Loan.direction == "out",
                    Loan.item_id.in_(loan_items),
                )
                .group_by(lent_year)
                .order_by(lent_year)
            )
        ],
    )

    return LibraryStats(
        works=scalar(select(func.count()).select_from(Work).where(in_works)),
        editions=scalar(select(func.count()).select_from(Edition).where(Edition.id.in_(editions))),
        physical_items=int(kinds.get("physical", 0)),
        digital_items=int(kinds.get("digital", 0)),
        creators=scalar(
            select(func.count(distinct(WorkContributor.creator_id))).where(
                WorkContributor.work_id.in_(works)
            )
        ),
        pages=pages,
        formats=by_edition(Edition.format),
        languages=by_edition(Edition.language),
        audiences=_counts(
            db.execute(select(Work.audience, func.count()).where(in_works).group_by(Work.audience))
        ),
        genres=[Count(code, None, int(n)) for code, n in genres],
        subjects=[Count(name, name, int(n)) for name, n in subjects],
        authors=[Count(str(i), name, int(n)) for i, name, n in authors],
        rooms=[
            Count(str(i) if i else None, name, int(n))
            for i, name, n in sorted(room_rows, key=lambda r: (r[0] is None, -r[2]))
        ],
        decades=[Count(str(int(d or 0)), None, int(n)) for d, n in decades],
        added=[Count(str(m), None, int(n)) for m, n in added if m],
        loans=loans,
    )


# ---------------------------------------------------------------- readers


@dataclass
class PersonStats:
    person_id: uuid.UUID
    name: str
    color: str | None
    finished: int = 0
    abandoned: int = 0
    reading: int = 0  # reading now (whatever the period)
    pages: int = 0
    rating_sum: int = 0
    rated: int = 0
    months: list[int] = field(default_factory=lambda: [0] * 12)
    unknown_month: int = 0  # finished in the year, month unknown

    @property
    def average_rating(self) -> float | None:
        return round(self.rating_sum / self.rated, 2) if self.rated else None


@dataclass
class ReadingStats:
    year: int | None
    years: list[Count]  # finished readings per year, all years (for the year picker)
    finished: int
    pages: int
    average_rating: float | None
    people: list[PersonStats]
    authors: list[Count]
    genres: list[Count]
    subjects: list[Count]


def _year_of(r: Reading) -> int | None:
    if r.finished_on is None or r.finished_precision == "unknown":
        return None
    return r.finished_on.year


def _pages(ctx: Ctx, readings: list[Reading]) -> dict[uuid.UUID, int]:
    """Pages of each reading: its edition, else the longest printed edition of the work."""
    edition_ids = {r.edition_id for r in readings if r.edition_id}
    by_edition: dict[uuid.UUID, int] = {}
    if edition_ids:
        by_edition = {
            i: p
            for i, p in ctx.db.execute(
                select(Edition.id, Edition.page_count).where(Edition.id.in_(edition_ids))
            )
            if p
        }
    work_ids = {r.work_id for r in readings}
    by_work: dict[uuid.UUID, int] = {}
    if work_ids:
        by_work = {
            w: int(p)
            for w, p in ctx.db.execute(
                select(EditionWork.work_id, func.max(Edition.page_count))
                .join(Edition, Edition.id == EditionWork.edition_id)
                .where(
                    EditionWork.work_id.in_(work_ids),
                    Edition.deleted_at.is_(None),
                    Edition.format != "audiobook",
                )
                .group_by(EditionWork.work_id)
            )
            if p
        }
    out = {}
    for r in readings:
        pages = by_edition.get(r.edition_id) if r.edition_id else None
        out[r.id] = pages or by_work.get(r.work_id, 0)
    return out


def readers(
    ctx: Ctx,
    library_id: uuid.UUID,
    *,
    year: int | None = None,
    person_ids: list[uuid.UUID] | None = None,
    group: Group | None = None,
) -> ReadingStats:
    """Who read what: per person and month for one year, or for all years."""
    ctx.require(library_id, Role.viewer)
    where: list[ColumnElement[bool]] = [
        Reading.library_id == library_id,
        Reading.deleted_at.is_(None),
        Work.deleted_at.is_(None),
    ]
    if group is not None and group.items:
        where.append(compile_filter(ctx, library_id, group))
    rows = list(
        ctx.db.scalars(select(Reading).join(Work, Work.id == Reading.work_id).where(*where))
    )
    participants: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    if rows:
        for reading_id, person_id in ctx.db.execute(
            select(ReadingParticipant.reading_id, ReadingParticipant.person_id).where(
                ReadingParticipant.reading_id.in_([r.id for r in rows])
            )
        ):
            participants[reading_id].append(person_id)
    wanted = set(person_ids or [])
    if wanted:
        rows = [r for r in rows if wanted & set(participants[r.id])]

    years = Counter(y for r in rows if r.status == "finished" and (y := _year_of(r)) is not None)
    finished = [r for r in rows if r.status == "finished" and (year is None or _year_of(r) == year)]
    abandoned = [
        r for r in rows if r.status == "abandoned" and (year is None or _year_of(r) == year)
    ]
    pages = _pages(ctx, finished)

    people: dict[uuid.UUID, PersonStats] = {}
    person_rows = ctx.db.execute(
        select(Person.id, Person.name, Person.color).where(
            Person.library_id == library_id, Person.deleted_at.is_(None)
        )
    ).all()
    names = {pid: (name, color) for pid, name, color in person_rows}

    def stats_of(pid: uuid.UUID) -> PersonStats | None:
        if pid not in names or (wanted and pid not in wanted):
            return None
        if pid not in people:
            people[pid] = PersonStats(pid, *names[pid])
        return people[pid]

    for r in finished:
        for pid in participants[r.id]:
            if (p := stats_of(pid)) is None:
                continue
            p.finished += 1
            p.pages += pages[r.id]
            if r.rating:
                p.rating_sum += r.rating
                p.rated += 1
            if year is not None:
                assert r.finished_on is not None
                if r.finished_precision in ("day", "month"):
                    p.months[r.finished_on.month - 1] += 1
                else:
                    p.unknown_month += 1
    for r in abandoned:
        for pid in participants[r.id]:
            if (p := stats_of(pid)) is not None:
                p.abandoned += 1
    for r in rows:
        if r.status == "reading":
            for pid in participants[r.id]:
                if (p := stats_of(pid)) is not None:
                    p.reading += 1

    finished_works = [r.work_id for r in finished]
    authors: list[Count] = []
    genres: list[Count] = []
    subjects: list[Count] = []
    if finished_works:
        per_work = Counter(finished_works)
        creator_of: dict[uuid.UUID, list[tuple[uuid.UUID, str]]] = defaultdict(list)
        for work_id, cid, name in ctx.db.execute(
            select(WorkContributor.work_id, Creator.id, Creator.name)
            .join(Creator, Creator.id == WorkContributor.creator_id)
            .where(WorkContributor.work_id.in_(per_work), WorkContributor.role == "author")
        ):
            creator_of[work_id].append((cid, name))
        by_author: Counter[tuple[uuid.UUID, str]] = Counter()
        for work_id, n in per_work.items():
            for c in creator_of[work_id]:
                by_author[c] += n
        authors = [
            Count(str(cid), name, n)
            for (cid, name), n in sorted(by_author.items(), key=lambda kv: (-kv[1], kv[0][1]))[:TOP]
        ]
        by_genre: Counter[str] = Counter()
        for work_id, code in ctx.db.execute(
            select(WorkGenre.work_id, WorkGenre.genre).where(WorkGenre.work_id.in_(per_work))
        ):
            by_genre[code] += per_work[work_id]
        genres = [
            Count(code, None, n)
            for code, n in sorted(by_genre.items(), key=lambda kv: (-kv[1], kv[0]))
        ]
        by_subject: Counter[str] = Counter()
        for work_id, name in ctx.db.execute(
            select(WorkSubject.work_id, WorkSubject.name).where(WorkSubject.work_id.in_(per_work))
        ):
            by_subject[name] += per_work[work_id]
        subjects = [
            Count(name, name, n)
            for name, n in sorted(by_subject.items(), key=lambda kv: (-kv[1], kv[0]))[:TOP]
        ]

    rated = [r.rating for r in finished if r.rating]
    return ReadingStats(
        year=year,
        years=[Count(str(y), None, n) for y, n in sorted(years.items())],
        finished=len(finished),
        pages=sum(pages.values()),
        average_rating=round(sum(rated) / len(rated), 2) if rated else None,
        people=sorted(people.values(), key=lambda p: (-p.finished, -p.reading, p.name)),
        authors=authors,
        genres=genres,
        subjects=subjects,
    )
