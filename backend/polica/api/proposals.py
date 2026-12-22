"""Reviewing proposals (change sets from MCP): list, detail, approve, reject."""

import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field, StringConstraints

from polica.api.deps import CtxDep, State
from polica.models import ChangeSet, User
from polica.services import proposals as svc
from polica.services.context import Ctx

router = APIRouter(prefix="/libraries/{library_id}", tags=["proposals"])

ChangeStatus = Literal[
    "pending", "approved", "modified", "rejected", "conflict", "withdrawn", "expired"
]


class ChangeSetOut(BaseModel):
    id: uuid.UUID
    title: str
    summary: str | None
    source: str
    client_name: str | None
    created_by_user_id: uuid.UUID | None
    created_by_name: str | None
    status: Literal["pending", "partial", "done"]
    created_at: datetime
    updated_at: datetime
    counts: dict[str, int]
    # The kinds of records the set changes, and its least sure change.
    entity_types: list[str]
    min_confidence: float | None


class ProposalFacets(BaseModel):
    entity_types: list[str]
    clients: list[str]


class ChangeOut(BaseModel):
    id: uuid.UUID
    position: int
    op: Literal["create", "update", "delete", "move"]
    entity_type: str
    entity_id: uuid.UUID | None
    ref: str | None
    data: dict[str, Any] | None
    applied_data: dict[str, Any] | None
    before: dict[str, Any] | None
    current: dict[str, Any] | None
    base_version: int | None
    current_version: int | None
    reason: str | None
    confidence: float | None
    evidence: str | None
    warnings: list[dict[str, Any]] | None
    status: ChangeStatus
    decided_by_user_id: uuid.UUID | None
    decided_at: datetime | None
    comment: str | None
    history_group_id: uuid.UUID | None
    created_at: datetime
    label: str
    conflict: bool
    stale: bool
    depends_on: list[str]


class ChangeSetDetail(ChangeSetOut):
    changes: list[ChangeOut]
    # Readable names of the records the changes mention, by id.
    labels: dict[str, str]


class PendingCount(BaseModel):
    pending: int


Comment = Annotated[str, StringConstraints(max_length=2000)]


class ApproveIn(BaseModel):
    change_ids: Annotated[list[uuid.UUID], Field(min_length=1, max_length=svc.MAX_PER_SET)]
    # "Approve with changes": the data to apply instead of the proposed data.
    overrides: dict[uuid.UUID, dict[str, Any]] = Field(default_factory=dict)
    # Apply even when the record was changed since the proposal.
    force: bool = False
    comment: Comment | None = None


class RejectIn(BaseModel):
    change_ids: Annotated[list[uuid.UUID], Field(min_length=1, max_length=svc.MAX_PER_SET)]
    comment: Comment | None = None


class DecisionOut(BaseModel):
    applied: list[uuid.UUID]
    conflicts: list[uuid.UUID]
    rejected: list[uuid.UUID] = Field(default_factory=list)
    history_group_id: uuid.UUID | None = None


def _set_out(ctx: Ctx, cs: ChangeSet) -> dict[str, Any]:
    author = ctx.db.get(User, cs.created_by_user_id) if cs.created_by_user_id else None
    return {
        "id": cs.id,
        "title": cs.title,
        "summary": cs.summary,
        "source": cs.source,
        "client_name": cs.client_name,
        "created_by_user_id": cs.created_by_user_id,
        "created_by_name": author.display_name if author else None,
        "status": cs.status,
        "created_at": cs.created_at,
        "updated_at": cs.updated_at,
        "counts": svc.counts(cs),
        "entity_types": sorted({c.entity_type for c in cs.changes}),
        "min_confidence": min(
            (c.confidence for c in cs.changes if c.confidence is not None), default=None
        ),
    }


def change_out(state: svc.ChangeState) -> ChangeOut:
    c = state.change
    return ChangeOut(
        id=c.id,
        position=c.position,
        op=c.op,
        entity_type=c.entity_type,
        entity_id=c.entity_id,
        ref=c.ref,
        data=None if state.hidden else c.data,
        applied_data=None if state.hidden else c.applied_data,
        before=None if state.hidden else c.before,
        current=state.current,
        base_version=c.base_version,
        current_version=state.current_version,
        reason=c.reason,
        confidence=c.confidence,
        evidence=c.evidence,
        warnings=c.warnings,
        status=c.status,
        decided_by_user_id=c.decided_by_user_id,
        decided_at=c.decided_at,
        comment=c.comment,
        history_group_id=c.history_group_id,
        created_at=c.created_at,
        label=state.label,
        conflict=state.conflict,
        stale=state.stale,
        depends_on=state.depends_on,
    )


def set_detail(ctx: Ctx, library_id: uuid.UUID, cs: ChangeSet) -> ChangeSetDetail:
    states = [svc.describe(ctx, library_id, c) for c in cs.changes]
    return ChangeSetDetail(
        **_set_out(ctx, cs),
        changes=[change_out(s) for s in states],
        labels=svc.reference_labels(ctx, library_id, states),
    )


@router.get("/change-sets", response_model=list[ChangeSetOut])
def list_change_sets(
    library_id: uuid.UUID,
    ctx: CtxDep,
    state: State,
    status: Literal["open", "pending", "partial", "done"] | None = None,
    entity_type: Annotated[str | None, Query(max_length=40)] = None,
    client: Annotated[str | None, Query(max_length=200)] = None,
    confidence: Literal["high", "low"] | None = None,
    limit: int = 100,
) -> Any:
    sets = svc.list_sets(
        ctx,
        library_id,
        status=status,
        entity_type=entity_type,
        client=client,
        confidence=confidence,
        limit=limit,
        expire_days=state.settings.proposal_expire_days,
    )
    return [_set_out(ctx, cs) for cs in sets]


@router.get("/change-sets/facets", response_model=ProposalFacets)
def change_set_facets(library_id: uuid.UUID, ctx: CtxDep) -> Any:
    types, clients = svc.facets(ctx, library_id)
    return ProposalFacets(entity_types=types, clients=clients)


@router.get("/change-sets/{set_id}", response_model=ChangeSetDetail)
def get_change_set(library_id: uuid.UUID, set_id: uuid.UUID, ctx: CtxDep) -> Any:
    return set_detail(ctx, library_id, svc.get_set(ctx, library_id, set_id))


@router.get("/proposals/count", response_model=PendingCount)
def pending_count(library_id: uuid.UUID, ctx: CtxDep) -> Any:
    return {"pending": svc.pending_count(ctx, library_id)}


@router.post("/proposals/approve", response_model=DecisionOut)
def approve(library_id: uuid.UUID, body: ApproveIn, ctx: CtxDep) -> Any:
    result = svc.approve(
        ctx,
        library_id,
        body.change_ids,
        overrides=body.overrides,
        force=body.force,
        comment=body.comment,
    )
    return DecisionOut(
        applied=[c.id for c in result.applied],
        conflicts=[c.id for c in result.conflicts],
        history_group_id=result.history_group_id,
    )


@router.post("/proposals/reject", response_model=DecisionOut)
def reject(library_id: uuid.UUID, body: RejectIn, ctx: CtxDep) -> Any:
    rows = svc.reject(ctx, library_id, body.change_ids, comment=body.comment)
    return DecisionOut(applied=[], conflicts=[], rejected=[c.id for c in rows])
