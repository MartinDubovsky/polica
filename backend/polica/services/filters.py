"""Filter trees for works: groups combined with AND / OR, any node negated (NOT).

The same JSON model is used by the library view, saved views and (later) the
calendar, statistics and export:

    {"op": "and", "items": [
        {"field": "format", "values": ["print_book"]},
        {"field": "list", "values": ["<id>"], "negate": true},
        {"op": "or", "items": [...]}
    ]}

A condition matches when the work has *any* of the values. Conditions with an
empty ``values`` list test for presence (``series`` with no values = "is part
of a series"). Fields that need a range take ``[min, max]`` where either end may
be null.
"""

import uuid
from datetime import date, datetime, time, timedelta
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import ColumnElement, Select, and_, exists, not_, or_, select, true
from sqlalchemy.orm import aliased

from polica import isbn as isbnlib
from polica.models import (
    Bookcase,
    Edition,
    EditionWork,
    Item,
    ListEntry,
    Reading,
    ReadingParticipant,
    Shelf,
    Wish,
    Work,
    WorkContributor,
    WorkGenre,
    WorkList,
    WorkSubject,
)
from polica.search import matching_works
from polica.services.context import Ctx
from polica.services.errors import InvalidInput

FieldName = Literal[
    "q",
    "format",
    "audience",
    "language",
    "creator",
    "series",
    "genre",
    "subject",
    "room",
    "bookcase",
    "shelf",
    "unplaced",
    "list",
    "year",
    "added",
    "ownership",
    "condition",
    "signed",
    "first_edition",
    "has_cover",
    "has_copy",
    "wish",
    "read_status",
    "reader",
    "read_by",
    "reading_by",
    "rating",
]
Value = Annotated[str, StringConstraints(max_length=300)] | int | float | None

MAX_DEPTH = 5
MAX_CONDITIONS = 100


class Condition(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field: FieldName
    values: Annotated[list[Value], Field(max_length=500)] = Field(default_factory=list)
    negate: bool = False


class Group(BaseModel):
    model_config = ConfigDict(extra="forbid")

    op: Literal["and", "or"] = "and"
    items: Annotated[list[Condition | Group], Field(max_length=MAX_CONDITIONS)] = Field(
        default_factory=list
    )
    negate: bool = False


Group.model_rebuild()


def parse(data: Any) -> Group:
    """Validate a filter coming from a client or a saved view."""
    try:
        group = Group.model_validate(data)
    except ValueError as exc:
        raise InvalidInput("invalid filter", field="filter") from exc
    if _depth(group) > MAX_DEPTH or _count(group) > MAX_CONDITIONS:
        raise InvalidInput("filter too complex", field="filter")
    return group


def _depth(node: Condition | Group) -> int:
    if isinstance(node, Condition):
        return 0
    return 1 + max((_depth(i) for i in node.items), default=0)


def _count(node: Condition | Group) -> int:
    if isinstance(node, Condition):
        return 1
    return sum(_count(i) for i in node.items)


# ---------------------------------------------------------------- compiling


def _uuids(values: list[Any]) -> list[uuid.UUID]:
    out = []
    for v in values:
        try:
            out.append(uuid.UUID(str(v)))
        except ValueError:
            raise InvalidInput("invalid id in filter", field="filter") from None
    return out


def _strings(values: list[Any]) -> list[str]:
    return [str(v) for v in values if v is not None]


def _range(values: list[Any]) -> tuple[Any, Any]:
    if len(values) > 2:
        raise InvalidInput("a range has two values", field="filter")
    low = values[0] if values else None
    high = values[1] if len(values) > 1 else None
    return low, high


def _date(value: Any) -> date | None:
    if value in (None, ""):
        return None
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise InvalidInput("invalid date in filter", field="filter") from None


def alive_editions() -> Select[Any]:
    return (
        select(Edition.id)
        .join(EditionWork, EditionWork.edition_id == Edition.id)
        .where(EditionWork.work_id == Work.id, Edition.deleted_at.is_(None))
    )


def items_of_work() -> Select[Any]:
    return (
        select(Item.id)
        .join(EditionWork, EditionWork.edition_id == Item.edition_id)
        .join(Edition, Edition.id == Item.edition_id)
        .where(
            EditionWork.work_id == Work.id,
            Item.deleted_at.is_(None),
            Edition.deleted_at.is_(None),
        )
    )


def _any_or_present(column: Any, values: list[Any]) -> ColumnElement[bool]:
    expr: ColumnElement[bool] = column.in_(values) if values else column.is_not(None)
    return expr


class Compiler:
    """Turns a filter tree into a SQL condition on ``Work`` for one library."""

    def __init__(self, ctx: Ctx, library_id: uuid.UUID) -> None:
        self.ctx = ctx
        self.library_id = library_id

    def __call__(self, node: Condition | Group) -> ColumnElement[bool]:
        if isinstance(node, Group):
            parts = [self(i) for i in node.items]
            if not parts:
                expr: ColumnElement[bool] = true()
            else:
                expr = and_(*parts) if node.op == "and" else or_(*parts)
        else:
            expr = self.condition(node)
        return not_(expr) if node.negate else expr

    def condition(self, c: Condition) -> ColumnElement[bool]:
        v = c.values
        match c.field:
            case "q":
                return self._text(" ".join(_strings(v)))
            case "format":
                return alive_editions().where(_any_or_present(Edition.format, _strings(v))).exists()
            case "language":
                return (
                    alive_editions().where(_any_or_present(Edition.language, _strings(v))).exists()
                )
            case "audience":
                return _any_or_present(Work.audience, _strings(v))
            case "series":
                return _any_or_present(Work.series_id, _uuids(v))
            case "creator":
                cond = WorkContributor.work_id == Work.id
                if v:
                    cond = and_(cond, WorkContributor.creator_id.in_(_uuids(v)))
                return exists(select(WorkContributor.work_id).where(cond))
            case "genre":
                cond = WorkGenre.work_id == Work.id
                if v:
                    cond = and_(cond, WorkGenre.genre.in_(_strings(v)))
                return exists(select(WorkGenre.work_id).where(cond))
            case "subject":
                cond = WorkSubject.work_id == Work.id
                if v:
                    cond = and_(cond, WorkSubject.name.in_(_strings(v)))
                return exists(select(WorkSubject.work_id).where(cond))
            case "shelf":
                return items_of_work().where(_any_or_present(Item.shelf_id, _uuids(v))).exists()
            case "bookcase" | "room":
                shelves = select(Shelf.id).join(Bookcase, Bookcase.id == Shelf.bookcase_id)
                if c.field == "bookcase":
                    shelves = shelves.where(_any_or_present(Bookcase.id, _uuids(v)))
                else:
                    shelves = shelves.where(_any_or_present(Bookcase.room_id, _uuids(v)))
                return items_of_work().where(Item.shelf_id.in_(shelves)).exists()
            case "unplaced":
                return (
                    items_of_work()
                    .where(
                        Item.kind == "physical",
                        Item.shelf_id.is_(None),
                        Item.ownership == "owned",
                    )
                    .exists()
                )
            case "list":
                return self._lists(_uuids(v))
            case "year":
                low, high = _range(v)
                parts: list[ColumnElement[bool]] = [Work.first_published_year.is_not(None)]
                if low is not None:
                    parts.append(Work.first_published_year >= int(low))
                if high is not None:
                    parts.append(Work.first_published_year <= int(high))
                return and_(*parts)
            case "added":
                start, end = (_date(x) for x in _range(v))
                bounds: list[ColumnElement[bool]] = [true()]
                if start:
                    bounds.append(Work.created_at >= datetime.combine(start, time.min))
                if end:
                    bounds.append(
                        Work.created_at < datetime.combine(end + timedelta(days=1), time.min)
                    )
                return and_(*bounds)
            case "ownership":
                return items_of_work().where(_any_or_present(Item.ownership, _strings(v))).exists()
            case "condition":
                return items_of_work().where(_any_or_present(Item.condition, _strings(v))).exists()
            case "signed":
                return items_of_work().where(Item.signed.is_(True)).exists()
            case "first_edition":
                return items_of_work().where(Item.first_edition.is_(True)).exists()
            case "has_copy":
                return items_of_work().exists()
            case "has_cover":
                return alive_editions().where(Edition.cover_id.is_not(None)).exists()
            case "read_status":
                return self._readings(status=_strings(v))
            case "reader":
                return self._readings(people=_uuids(v))
            case "read_by":
                return self._readings(status=["finished"], people=_uuids(v))
            case "reading_by":
                return self._readings(status=["reading"], people=_uuids(v))
            case "rating":
                low, high = _range(v)
                r = aliased(Reading)
                cond = and_(r.work_id == Work.id, r.deleted_at.is_(None), r.rating.is_not(None))
                if low is not None:
                    cond = and_(cond, r.rating >= int(low))
                if high is not None:
                    cond = and_(cond, r.rating <= int(high))
                return exists(select(r.id).where(cond).correlate(Work))
            case "wish":
                cond = and_(Wish.work_id == Work.id, Wish.deleted_at.is_(None))
                if v:
                    cond = and_(cond, Wish.kind.in_(_strings(v)))
                return exists(select(Wish.id).where(cond))
        raise InvalidInput("unknown filter field", field="filter")  # pragma: no cover

    def _text(self, raw: str) -> ColumnElement[bool]:
        norm = isbnlib.normalize(raw)
        if norm is not None:
            return alive_editions().where(Edition.isbn13 == norm[0]).exists()
        ids = matching_works(self.library_id, raw)
        return Work.id.in_(ids.order_by(None)) if ids is not None else true()

    def _readings(
        self, *, status: list[str] | None = None, people: list[uuid.UUID] | None = None
    ) -> ColumnElement[bool]:
        """The work has a reading with one of the statuses, by one of the people.

        Aliased, so it also works inside queries that select readings themselves.
        """
        r = aliased(Reading)
        cond = and_(r.work_id == Work.id, r.deleted_at.is_(None))
        if status:
            cond = and_(cond, r.status.in_(status))
        if people:
            p = aliased(ReadingParticipant)
            cond = and_(cond, r.id.in_(select(p.reading_id).where(p.person_id.in_(people))))
        return exists(select(r.id).where(cond).correlate(Work))

    def _lists(self, ids: list[uuid.UUID]) -> ColumnElement[bool]:
        # Only lists the user can see count; someone else's personal list matches nothing.
        visible = select(WorkList.id).where(
            WorkList.library_id == self.library_id,
            WorkList.deleted_at.is_(None),
            or_(WorkList.owner_user_id.is_(None), WorkList.owner_user_id == self.ctx.actor.user_id),
        )
        if ids:
            visible = visible.where(WorkList.id.in_(ids))
        cond = and_(ListEntry.work_id == Work.id, ListEntry.list_id.in_(visible))
        # correlate only Work: the outer query may itself join ListEntry (list order)
        return exists(select(ListEntry.work_id).where(cond).correlate(Work))


def compile_filter(ctx: Ctx, library_id: uuid.UUID, group: Group | None) -> ColumnElement[bool]:
    return Compiler(ctx, library_id)(group) if group else true()
