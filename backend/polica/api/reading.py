"""Readings and loans overviews, reminders and the iCal calendar."""

import json
import uuid
from datetime import date, datetime
from typing import Annotated, Any

from fastapi import APIRouter, Query
from fastapi.responses import Response
from pydantic import BaseModel

from polica.api.browse import LoanOut, ReadingOut, WorkCard
from polica.api.deps import DB, CtxDep, State
from polica.api.entities import to_out
from polica.models import Work
from polica.services import browse as browse_svc
from polica.services import calendar, filters
from polica.services import reading as svc
from polica.services.errors import InvalidInput, NotFound

router = APIRouter(prefix="/libraries/{library_id}", tags=["reading"])
feeds = APIRouter(tags=["reading"])


class ReadingView(BaseModel):
    reading: ReadingOut  # type: ignore[valid-type]
    work: WorkCard


class LoanView(BaseModel):
    loan: LoanOut  # type: ignore[valid-type]
    work: WorkCard


def _work_cards(ctx: Any, works: list[Any]) -> dict[uuid.UUID, WorkCard]:
    unique = list({w.id: w for w in works}.values())
    return {
        c.id: WorkCard.model_validate(c, from_attributes=True)
        for c in browse_svc.cards(ctx, unique)
    }


def _group(raw: str | None) -> filters.Group | None:
    if not raw:
        return None
    try:
        return filters.parse(json.loads(raw))
    except ValueError:
        raise InvalidInput("invalid filter", field="filter") from None


@router.get("/readings/overview", response_model=list[ReadingView])
def readings_overview(
    library_id: uuid.UUID,
    ctx: CtxDep,
    start: date | None = None,
    end: date | None = None,
    person_id: list[uuid.UUID] = Query(default_factory=list),
    status: list[svc.Status] = Query(default_factory=list),
    work_id: uuid.UUID | None = None,
    filter: str | None = Query(None, max_length=20_000, description="Filter tree of works"),
    limit: int = Query(2000, ge=1, le=5000),
) -> Any:
    """Readings overlapping a period (calendar, timeline), with a card of the work."""
    rows = svc.readings(
        ctx,
        library_id,
        start=start,
        end=end,
        person_ids=person_id,
        work_id=work_id,
        status=list(status),
        group=_group(filter),
        limit=limit,
    )
    works = [w for r in rows if (w := ctx.db.get(Work, r.work_id))]
    cards = _work_cards(ctx, works)
    return [
        ReadingView(reading=to_out(ReadingOut, svc.READING, ctx, r), work=cards[r.work_id])
        for r in rows
        if r.work_id in cards
    ]


def _loan_views(ctx: Any, rows: list[svc.LoanRow]) -> list[LoanView]:
    cards = _work_cards(ctx, [r.work for r in rows])
    return [
        LoanView(loan=to_out(LoanOut, svc.LOAN, ctx, r.loan), work=cards[r.work.id]) for r in rows
    ]


@router.get("/loans/overview", response_model=list[LoanView])
def loans_overview(
    library_id: uuid.UUID,
    ctx: CtxDep,
    state: svc.LoanState = "active",
    direction: Annotated[str | None, Query(pattern="^(in|out)$")] = None,
    person_id: uuid.UUID | None = None,
) -> Any:
    """Loans with a card of the work: active, overdue, returned or all."""
    rows = svc.loans(ctx, library_id, state=state, direction=direction, person_id=person_id)
    return _loan_views(ctx, rows)


@router.get("/reminders", response_model=list[LoanView])
def reminders(library_id: uuid.UUID, ctx: CtxDep) -> Any:
    """Open loans that are due within a week or overdue."""
    return _loan_views(ctx, svc.reminders(ctx, library_id))


# ---------------------------------------------------------------- calendar


class FeedInfo(BaseModel):
    active: bool
    created_at: datetime | None


class FeedLink(BaseModel):
    url: str


def _ics(body: str, filename: str) -> Response:
    return Response(
        body,
        media_type="text/calendar; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/calendar.ics", response_class=Response)
def calendar_export(library_id: uuid.UUID, ctx: CtxDep) -> Response:
    """One-time export of finished readings and loan due dates."""
    events = calendar.events(ctx, library_id)
    return _ics(calendar.render("Polica", events), "polica.ics")


@router.get("/calendar-feed", response_model=FeedInfo)
def feed_info(library_id: uuid.UUID, ctx: CtxDep) -> FeedInfo:
    feed = calendar.feed_of(ctx, library_id)
    return FeedInfo(active=feed is not None, created_at=feed.created_at if feed else None)


@router.post("/calendar-feed", response_model=FeedLink)
def feed_create(library_id: uuid.UUID, ctx: CtxDep, state: State) -> FeedLink:
    """A new secret subscription link; the previous link stops working."""
    token = calendar.new_feed(ctx, library_id)
    return FeedLink(url=f"{state.settings.public_url.rstrip('/')}/ics/{token}.ics")


@router.delete("/calendar-feed", status_code=204)
def feed_revoke(library_id: uuid.UUID, ctx: CtxDep) -> None:
    calendar.revoke_feed(ctx, library_id)


@feeds.get("/ics/{token}.ics", response_class=Response, include_in_schema=False)
def feed(token: str, db: DB) -> Response:
    """The subscription itself: no session, the secret token identifies the user."""
    found = calendar.ctx_for_token(db, token)
    if found is None:
        raise NotFound("calendar not found")
    ctx, library_id = found
    events = calendar.events(ctx, library_id)  # also checks the membership
    return _ics(calendar.render("Polica", events), "polica.ics")
