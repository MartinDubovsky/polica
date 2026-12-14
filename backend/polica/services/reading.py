"""Readings and loans: entity specs, overviews for the calendar, timeline and
loans pages, and in-app reminders of loans that are due."""

import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator
from sqlalchemy import and_, false, or_, select, true

from polica.models import (
    Edition,
    EditionWork,
    Item,
    Loan,
    Person,
    Reading,
    ReadingParticipant,
    Work,
)
from polica.services import catalog, entities, libraries
from polica.services.context import Ctx, Role
from polica.services.entities import EntitySpec, Reference, count_where
from polica.services.errors import InvalidInput
from polica.services.filters import Group, compile_filter

Status = Literal["reading", "finished", "abandoned"]
Precision = Literal["day", "month", "year", "unknown"]
ParticipantRole = Literal["reader", "listener", "read_aloud", "together"]
Text = Annotated[str, StringConstraints(max_length=20_000)]


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ParticipantIn(_In):
    person_id: uuid.UUID
    role: ParticipantRole = "reader"


def _normalize(d: date | None, precision: str) -> date | None:
    """Store imprecise dates as the first day of their month or year."""
    if d is None or precision == "day":
        return d
    if precision == "month":
        return d.replace(day=1)
    if precision == "year":
        return d.replace(month=1, day=1)
    return None


# ---------------------------------------------------------------- readings


class ReadingCreate(_In):
    work_id: uuid.UUID
    edition_id: uuid.UUID | None = None
    item_id: uuid.UUID | None = None
    participants: Annotated[list[ParticipantIn], Field(min_length=1, max_length=20)]
    status: Status = "reading"
    started_on: date | None = None
    started_precision: Precision = "day"
    finished_on: date | None = None
    finished_precision: Precision = "day"
    progress_page: Annotated[int, Field(ge=0, le=100_000)] | None = None
    progress_percent: Annotated[int, Field(ge=0, le=100)] | None = None
    rating: Annotated[int, Field(ge=1, le=5)] | None = None
    review: Text | None = None

    @model_validator(mode="after")
    def _dates(self) -> "ReadingCreate":
        self.started_on = _normalize(self.started_on, self.started_precision)
        self.finished_on = _normalize(self.finished_on, self.finished_precision)
        if self.started_on and self.finished_on and self.finished_on < self.started_on:
            raise ValueError("finished before started")
        return self


class ReadingUpdate(_In):
    work_id: uuid.UUID | None = None
    edition_id: uuid.UUID | None = None
    item_id: uuid.UUID | None = None
    participants: Annotated[list[ParticipantIn], Field(min_length=1, max_length=20)] | None = None
    status: Status | None = None
    started_on: date | None = None
    started_precision: Precision | None = None
    finished_on: date | None = None
    finished_precision: Precision | None = None
    progress_page: Annotated[int, Field(ge=0, le=100_000)] | None = None
    progress_percent: Annotated[int, Field(ge=0, le=100)] | None = None
    rating: Annotated[int, Field(ge=1, le=5)] | None = None
    review: Text | None = None

    @model_validator(mode="after")
    def _dates(self) -> "ReadingUpdate":
        if self.started_on is not None and self.started_precision:
            self.started_on = _normalize(self.started_on, self.started_precision)
        if self.finished_on is not None and self.finished_precision:
            self.finished_on = _normalize(self.finished_on, self.finished_precision)
        return self


def _reading_snapshot(ctx: Ctx, obj: Reading) -> dict[str, Any]:
    return {"participants": [{"person_id": p.person_id, "role": p.role} for p in obj.participants]}


def _reading_apply(ctx: Ctx, obj: Reading, data: dict[str, Any]) -> None:
    if data.get("participants") is None:
        return
    existing = {p.person_id: p for p in obj.participants}
    rows: list[ReadingParticipant] = []
    for p in data["participants"]:
        pid = uuid.UUID(str(p["person_id"]))
        if any(r.person_id == pid for r in rows):
            continue
        row = existing.get(pid) or ReadingParticipant(person_id=pid)
        row.role = p.get("role") or "reader"
        row.position = len(rows)
        rows.append(row)
    obj.participants = rows


def _participant_refs(data: dict[str, Any]) -> list[tuple[str, Any]]:
    return [("person", p["person_id"]) for p in data.get("participants") or []]


def _reading_validate(ctx: Ctx, library_id: uuid.UUID, data: dict[str, Any], obj: Any) -> None:
    started = data.get("started_on", obj.started_on if obj else None)
    finished = data.get("finished_on", obj.finished_on if obj else None)
    if started and finished and finished < started:
        raise InvalidInput("finished before started", field="finished_on")
    work_id = data.get("work_id") or (obj.work_id if obj else None)
    edition_id = data.get("edition_id", obj.edition_id if obj else None)
    item_id = data.get("item_id", obj.item_id if obj else None)
    if edition_id and work_id:
        linked = ctx.db.scalar(
            select(EditionWork.edition_id).where(
                EditionWork.edition_id == edition_id, EditionWork.work_id == work_id
            )
        )
        if linked is None:
            raise InvalidInput("edition is not of this work", field="edition_id")
    if item_id and edition_id:
        item = ctx.db.get(Item, item_id)
        if item is None or item.edition_id != edition_id:
            raise InvalidInput("copy is not of this edition", field="item_id")


READING: EntitySpec = entities.register(
    EntitySpec(
        "reading",
        Reading,
        ReadingCreate,
        ReadingUpdate,
        references={
            "work_id": Reference("work"),
            "edition_id": Reference("edition"),
            "item_id": Reference("item"),
        },
        nested_snapshot=_reading_snapshot,
        nested_apply=_reading_apply,
        nested_references=_participant_refs,
        validate=_reading_validate,
    )
)


# ---------------------------------------------------------------- loans


class LoanCreate(_In):
    item_id: uuid.UUID
    direction: Literal["out", "in"]
    person_id: uuid.UUID
    lent_on: date
    due_on: date | None = None
    returned_on: date | None = None
    note: Text | None = None


class LoanUpdate(_In):
    item_id: uuid.UUID | None = None
    direction: Literal["out", "in"] | None = None
    person_id: uuid.UUID | None = None
    lent_on: date | None = None
    due_on: date | None = None
    returned_on: date | None = None
    note: Text | None = None


def _loan_validate(ctx: Ctx, library_id: uuid.UUID, data: dict[str, Any], obj: Any) -> None:
    lent = data.get("lent_on", obj.lent_on if obj else None)
    for key in ("due_on", "returned_on"):
        value = data.get(key, getattr(obj, key) if obj else None)
        if lent and value and value < lent:
            raise InvalidInput("date before the loan started", field=key)
    item_id = data.get("item_id") or (obj.item_id if obj else None)
    returned = data.get("returned_on", obj.returned_on if obj else None)
    if item_id and returned is None:
        # one open loan per copy
        stmt = select(Loan.id).where(
            Loan.item_id == item_id, Loan.returned_on.is_(None), Loan.deleted_at.is_(None)
        )
        if obj is not None:
            stmt = stmt.where(Loan.id != obj.id)
        if ctx.db.scalar(stmt) is not None:
            raise InvalidInput("the copy is already on loan", field="item_id", code="on_loan")


LOAN: EntitySpec = entities.register(
    EntitySpec(
        "loan",
        Loan,
        LoanCreate,
        LoanUpdate,
        references={"item_id": Reference("item"), "person_id": Reference("person")},
        validate=_loan_validate,
    )
)


# Readings go with their work, loans with their copy; people with readings or loans
# cannot be deleted. The catalogue specs are extended here to keep the modules apart.
def _chain_dependants(spec: EntitySpec, extra: Any) -> None:
    previous = spec.dependants

    def dependants(ctx: Ctx, obj: Any) -> list[tuple[EntitySpec, Any]]:
        return [*(previous(ctx, obj) if previous else []), *extra(ctx, obj)]

    spec.dependants = dependants


_chain_dependants(
    catalog.WORK,
    lambda ctx, w: [
        (READING, r)
        for r in ctx.db.scalars(
            select(Reading).where(Reading.work_id == w.id, Reading.deleted_at.is_(None))
        )
    ],
)
_chain_dependants(
    catalog.ITEM,
    lambda ctx, i: [
        (LOAN, x)
        for x in ctx.db.scalars(select(Loan).where(Loan.item_id == i.id, Loan.deleted_at.is_(None)))
    ],
)

_person_in_use = libraries.PERSON.in_use


def _person_in_use_all(ctx: Ctx, person: Person) -> list[tuple[str, int]]:
    readings = count_where(
        ctx.db,
        Reading,
        Reading.id.in_(
            select(ReadingParticipant.reading_id).where(ReadingParticipant.person_id == person.id)
        ),
    )
    loans = count_where(ctx.db, Loan, Loan.person_id == person.id)
    return [
        *(_person_in_use(ctx, person) if _person_in_use else []),
        ("reading", readings),
        ("loan", loans),
    ]


libraries.PERSON.in_use = _person_in_use_all


# ---------------------------------------------------------------- overviews


def readings(
    ctx: Ctx,
    library_id: uuid.UUID,
    *,
    start: date | None = None,
    end: date | None = None,
    person_ids: list[uuid.UUID] | None = None,
    work_id: uuid.UUID | None = None,
    status: list[str] | None = None,
    group: Group | None = None,
    limit: int = 2000,
) -> list[Reading]:
    """Readings that overlap the period [start, end], newest first.

    An open reading lasts until today; one without dates is only listed when no
    period is given.
    """
    ctx.require(library_id, Role.viewer)
    stmt = (
        select(Reading)
        .join(Work, Work.id == Reading.work_id)
        .where(
            Reading.library_id == library_id,
            Reading.deleted_at.is_(None),
            Work.deleted_at.is_(None),
        )
    )
    # an open reading lasts until today; a reading with one date is a single day
    today = date.today()
    if start is not None:
        stmt = stmt.where(
            or_(
                Reading.finished_on >= start,
                and_(
                    Reading.finished_on.is_(None),
                    Reading.status == "reading",
                    true() if today >= start else false(),
                ),
                and_(Reading.finished_on.is_(None), Reading.started_on >= start),
            )
        )
    if end is not None:
        stmt = stmt.where(
            or_(
                Reading.started_on <= end,
                and_(Reading.started_on.is_(None), Reading.finished_on <= end),
            )
        )
    if person_ids:
        stmt = stmt.where(
            Reading.id.in_(
                select(ReadingParticipant.reading_id).where(
                    ReadingParticipant.person_id.in_(person_ids)
                )
            )
        )
    if work_id is not None:
        stmt = stmt.where(Reading.work_id == work_id)
    if status:
        stmt = stmt.where(Reading.status.in_(status))
    if group is not None and group.items:
        stmt = stmt.where(compile_filter(ctx, library_id, group))
    stmt = stmt.order_by(
        Reading.finished_on.desc().nulls_first(), Reading.started_on.desc().nulls_last()
    ).limit(max(1, min(limit, 5000)))
    return list(ctx.db.scalars(stmt))


LoanState = Literal["active", "overdue", "returned", "all"]


@dataclass
class LoanRow:
    loan: Loan
    item: Item
    work: Work


def loans(
    ctx: Ctx,
    library_id: uuid.UUID,
    *,
    state: LoanState = "active",
    direction: str | None = None,
    item_ids: list[uuid.UUID] | None = None,
    person_id: uuid.UUID | None = None,
    limit: int = 1000,
) -> list[LoanRow]:
    ctx.require(library_id, Role.viewer)
    stmt = (
        select(Loan, Item, Work)
        .join(Item, Item.id == Loan.item_id)
        .join(Edition, Edition.id == Item.edition_id)
        .join(EditionWork, EditionWork.edition_id == Edition.id)
        .join(Work, Work.id == EditionWork.work_id)
        .where(
            Loan.library_id == library_id,
            Loan.deleted_at.is_(None),
            Item.deleted_at.is_(None),
            Work.deleted_at.is_(None),
        )
    )
    if state == "active":
        stmt = stmt.where(Loan.returned_on.is_(None))
    elif state == "overdue":
        stmt = stmt.where(Loan.returned_on.is_(None), Loan.due_on < date.today())
    elif state == "returned":
        stmt = stmt.where(Loan.returned_on.is_not(None))
    if direction:
        stmt = stmt.where(Loan.direction == direction)
    if item_ids is not None:
        stmt = stmt.where(Loan.item_id.in_(item_ids))
    if person_id is not None:
        stmt = stmt.where(Loan.person_id == person_id)
    if state == "returned":
        stmt = stmt.order_by(Loan.returned_on.desc())
    else:
        stmt = stmt.order_by(Loan.due_on.asc().nulls_last(), Loan.lent_on.asc())
    seen: set[uuid.UUID] = set()
    rows: list[LoanRow] = []
    # an edition with several works yields one row per work; keep the first
    for loan, item, work in ctx.db.execute(stmt.limit(max(1, min(limit, 5000)) * 2)):
        if loan.id in seen:
            continue
        seen.add(loan.id)
        rows.append(LoanRow(loan, item, work))
    return rows[:limit]


REMINDER_DAYS = 7


def reminders(ctx: Ctx, library_id: uuid.UUID, days: int = REMINDER_DAYS) -> list[LoanRow]:
    """Open loans due within ``days`` or already overdue (in-app reminders)."""
    horizon = date.today() + timedelta(days=days)
    return [
        r
        for r in loans(ctx, library_id, state="active")
        if r.loan.due_on is not None and r.loan.due_on <= horizon
    ]
