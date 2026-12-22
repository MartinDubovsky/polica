"""Statistics of the library and of its readers."""

import uuid
from typing import Any

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict

from polica.api.browse import WorkFilter
from polica.api.deps import CtxDep
from polica.services import stats as svc

router = APIRouter(prefix="/libraries/{library_id}/stats", tags=["stats"])


class _Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Count(_Out):
    key: str | None
    label: str | None
    count: int


class LoanStats(_Out):
    active_out: int
    active_in: int
    overdue: int
    lent_per_year: list[Count]


class LibraryStats(_Out):
    works: int
    editions: int
    physical_items: int
    digital_items: int
    creators: int
    pages: int
    formats: list[Count]
    languages: list[Count]
    audiences: list[Count]
    genres: list[Count]
    subjects: list[Count]
    authors: list[Count]
    rooms: list[Count]
    decades: list[Count]
    added: list[Count]
    loans: LoanStats


class PersonStats(_Out):
    person_id: uuid.UUID
    name: str
    color: str | None
    finished: int
    abandoned: int
    reading: int
    pages: int
    average_rating: float | None
    months: list[int]
    unknown_month: int


class ReadingStats(_Out):
    year: int | None
    years: list[Count]
    finished: int
    pages: int
    average_rating: float | None
    people: list[PersonStats]
    authors: list[Count]
    genres: list[Count]
    subjects: list[Count]


@router.get("/library", response_model=LibraryStats)
def library_stats(library_id: uuid.UUID, ctx: CtxDep, query: WorkFilter) -> Any:
    """Counts of the works that match the library filter."""
    return svc.library(ctx, library_id, query.group)


@router.get("/reading", response_model=ReadingStats)
def reading_stats(
    library_id: uuid.UUID,
    ctx: CtxDep,
    query: WorkFilter,
    year: int | None = Query(None, ge=1000, le=3000),
    person: list[uuid.UUID] = Query(default_factory=list),
) -> Any:
    """Readings of the works that match the filter, per person (and month, for a year)."""
    return svc.readers(ctx, library_id, year=year, person_ids=person, group=query.group)
