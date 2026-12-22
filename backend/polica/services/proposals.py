"""Proposals: changes suggested through MCP that a manager approves or rejects.

A proposal never touches library content until it is approved. Approval applies
the change through the generic write path (``entities``), so validation, history
and undo work exactly as for edits in the UI.

Within one change set, a proposed new record can be referred to before it exists:
a ``create`` change carries a ``ref`` name and other changes use the string
``"$ref:<name>"`` wherever an id is expected.
"""

import contextlib
import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from sqlalchemy import or_, select

from polica.db import utcnow, uuid7
from polica.models import (
    Bookcase,
    Change,
    ChangeSet,
    Creator,
    Edition,
    Item,
    Person,
    Room,
    Series,
    Work,
    WorkList,
)
from polica.services import browse, catalog, entities
from polica.services.context import Actor, Ctx, Role
from polica.services.errors import Conflict, Forbidden, InvalidInput, NotFound, ServiceError
from polica.text import fold

REF_PREFIX = "$ref:"
MAX_PER_CALL = 100
MAX_PER_SET = 1000
STALE_DAYS = 30
PROPOSABLE = (
    "work",
    "edition",
    "item",
    "creator",
    "series",
    "person",
    "reading",
    "loan",
    "note",
    "wish",
    "list",
    "room",
    "bookcase",
    "shelf",
)
MOVE_FIELDS = {"shelf_id", "shelf_position", "spine_box"}
UNDECIDED = ("pending", "conflict")
APPLIED = ("approved", "modified")

RefName = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_.-]{1,64}$")]


class ChangeIn(BaseModel):
    """One proposed change, as sent by an MCP client."""

    model_config = ConfigDict(extra="forbid")

    op: Literal["create", "update", "delete", "move"]
    entity: str
    id: uuid.UUID | None = None
    ref: RefName | None = None
    data: dict[str, Any] | None = None
    version: int | None = None
    reason: Annotated[str, StringConstraints(max_length=2000)] | None = None
    confidence: Annotated[float, Field(ge=0, le=1)] | None = None
    evidence: Annotated[str, StringConstraints(max_length=500)] | None = None


# ---------------------------------------------------------------- references


def refs_in(value: Any) -> set[str]:
    """Names of proposed records that ``value`` refers to."""
    if isinstance(value, str):
        return {value[len(REF_PREFIX) :]} if value.startswith(REF_PREFIX) else set()
    if isinstance(value, list):
        return set().union(*(refs_in(v) for v in value)) if value else set()
    if isinstance(value, dict):
        return set().union(*(refs_in(v) for v in value.values())) if value else set()
    return set()


def _substitute(value: Any, ids: dict[str, uuid.UUID]) -> Any:
    if isinstance(value, str) and value.startswith(REF_PREFIX):
        name = value[len(REF_PREFIX) :]
        if name not in ids:
            raise InvalidInput("unknown reference", code="unknown_ref", ref=name)
        return str(ids[name])
    if isinstance(value, list):
        return [_substitute(v, ids) for v in value]
    if isinstance(value, dict):
        return {k: _substitute(v, ids) for k, v in value.items()}
    return value


def _parse(schema: type[BaseModel], data: dict[str, Any]) -> None:
    """Type-check proposed data; references to proposed records get a stand-in id."""
    stand_in = {name: uuid7() for name in refs_in(data)}
    try:
        schema.model_validate(_substitute(data, stand_in))
    except ValidationError as exc:
        raise InvalidInput(
            "invalid data", errors=entities.jsonable(exc.errors(include_url=False))
        ) from exc


# ---------------------------------------------------------------- loading


def _load_set(ctx: Ctx, library_id: uuid.UUID, set_id: uuid.UUID) -> ChangeSet:
    ctx.require(library_id, Role.viewer)
    cs = ctx.db.get(ChangeSet, set_id)
    if cs is None or cs.library_id != library_id:
        raise NotFound("change set not found")
    return cs


def _target(ctx: Ctx, library_id: uuid.UUID, row: Change) -> Any | None:
    """The live record a change is about, or None when it is gone."""
    if row.entity_id is None:
        return None
    spec = entities.get_spec(row.entity_type)
    obj = ctx.db.get(spec.model, row.entity_id)
    if obj is None or obj.library_id != library_id or obj.deleted_at is not None:  # type: ignore[attr-defined]
        return None
    return obj


def _refresh_status(cs: ChangeSet) -> None:
    states = [c.status for c in cs.changes]
    undecided = sum(1 for s in states if s in UNDECIDED)
    if undecided == len(states):
        cs.status = "pending"
    elif undecided == 0:
        cs.status = "done"
    else:
        cs.status = "partial"
    cs.updated_at = utcnow()


def expire_old(ctx: Ctx, library_id: uuid.UUID, days: int) -> None:
    """Undecided proposals older than ``days`` expire (checked lazily when listed)."""
    limit = utcnow() - timedelta(days=days)
    rows = list(
        ctx.db.scalars(
            select(Change).where(
                Change.library_id == library_id,
                Change.status.in_(UNDECIDED),
                Change.created_at < limit,
            )
        )
    )
    sets: dict[uuid.UUID, ChangeSet] = {}
    for row in rows:
        row.status = "expired"
        row.decided_at = utcnow()
        cs = ctx.db.get(ChangeSet, row.change_set_id)
        if cs is not None:
            sets[cs.id] = cs
    ctx.db.flush()
    for cs in sets.values():
        _refresh_status(cs)


# ---------------------------------------------------------------- applying


def _ref_ids(rows: Iterable[Change]) -> dict[str, uuid.UUID]:
    return {
        r.ref: r.entity_id
        for r in rows
        if r.ref and r.entity_id is not None and r.status in APPLIED
    }


def _apply(
    ctx: Ctx,
    library_id: uuid.UUID,
    row: Change,
    ids: dict[str, uuid.UUID],
    data: dict[str, Any] | None = None,
) -> uuid.UUID | None:
    spec = entities.get_spec(row.entity_type)
    payload = _substitute(data if data is not None else row.data or {}, ids)
    if row.op == "create":
        obj = entities.create(ctx, spec, library_id, payload)
        return obj.id  # type: ignore[no-any-return]
    assert row.entity_id is not None
    if row.op in ("update", "move"):
        entities.update(ctx, spec, library_id, row.entity_id, payload, expected_version=None)
    else:
        entities.delete(ctx, spec, library_id, row.entity_id, expected_version=None, cascade=True)
    return None


def _dry_run(
    ctx: Ctx, library_id: uuid.UUID, rows: list[Change], ids: dict[str, uuid.UUID]
) -> dict[int, ServiceError]:
    """Apply ``rows`` in order inside a savepoint that is always rolled back.

    ``ids`` maps references to records created by already approved proposals.
    Returns the errors by position in ``rows``. Nothing is written.
    """
    errors: dict[int, ServiceError] = {}
    trial = Ctx(db=ctx.db, actor=ctx.actor)
    ids = dict(ids)
    outer = ctx.db.begin_nested()
    try:
        for i, row in enumerate(rows):
            try:
                with ctx.db.begin_nested():
                    new_id = _apply(trial, library_id, row, ids)
                    if row.op == "create" and row.ref and new_id is not None:
                        ids[row.ref] = new_id
            except ServiceError as exc:
                errors[i] = exc
    finally:
        outer.rollback()
    return errors


# ---------------------------------------------------------------- duplicates


def _name_of(ctx: Ctx, rows: list[Change], value: Any) -> str | None:
    """Name of a creator given by id or by reference to a proposed one."""
    if isinstance(value, str) and value.startswith(REF_PREFIX):
        name = value[len(REF_PREFIX) :]
        for r in rows:
            if r.ref == name and r.data:
                n = r.data.get("name")
                return n if isinstance(n, str) else None
        return None
    try:
        creator = ctx.db.get(Creator, uuid.UUID(str(value)))
    except ValueError:
        return None
    return creator.name if creator is not None else None


def _pending_creates(ctx: Ctx, library_id: uuid.UUID, entity: str) -> list[Change]:
    return list(
        ctx.db.scalars(
            select(Change).where(
                Change.library_id == library_id,
                Change.entity_type == entity,
                Change.op == "create",
                Change.status.in_(UNDECIDED),
            )
        )
    )


def _warnings(
    ctx: Ctx, library_id: uuid.UUID, row: Change, rows: list[Change]
) -> list[dict[str, Any]]:
    """Possible duplicates among existing records and undecided proposals."""
    if row.op != "create" or not row.data:
        return []
    data = row.data
    out: list[dict[str, Any]] = []
    pending = [c for c in _pending_creates(ctx, library_id, row.entity_type) if c is not row]
    if row.entity_type == "work" and isinstance(data.get("title"), str):
        authors = [
            n
            for c in data.get("contributors") or []
            if isinstance(c, dict) and (n := _name_of(ctx, rows, c.get("creator_id")))
        ]
        works = catalog.possible_duplicates(ctx, library_id, title=data["title"], authors=authors)
        if works:
            out.append({"code": "possible_duplicate", "ids": [str(w.id) for w in works]})
        key = fold(data["title"])
        same = [str(c.id) for c in pending if fold(str((c.data or {}).get("title", ""))) == key]
        if same:
            out.append({"code": "duplicate_proposal", "ids": same})
    elif row.entity_type == "edition" and data.get("isbn13"):
        isbn = str(data["isbn13"])
        held = catalog.find_by_isbn(ctx, library_id, isbn)
        if held:
            out.append({"code": "possible_duplicate", "ids": [str(h.work.id) for h in held]})
        same = [str(c.id) for c in pending if (c.data or {}).get("isbn13") == isbn]
        if same:
            out.append({"code": "duplicate_proposal", "ids": same})
    elif row.entity_type in ("creator", "series", "person") and isinstance(data.get("name"), str):
        model: Any = {"creator": Creator, "series": Series, "person": Person}[row.entity_type]
        key = fold(data["name"])
        found = [
            str(o.id)
            for o in ctx.db.scalars(
                select(model).where(model.library_id == library_id, model.deleted_at.is_(None))
            )
            if fold(o.name) == key
        ]
        if found:
            out.append({"code": "possible_duplicate", "ids": found})
        same = [str(c.id) for c in pending if fold(str((c.data or {}).get("name", ""))) == key]
        if same:
            out.append({"code": "duplicate_proposal", "ids": same})
    return out


# ---------------------------------------------------------------- proposing


def _prepare(ctx: Ctx, library_id: uuid.UUID, ch: ChangeIn, known: dict[str, Change]) -> Change:
    if ch.entity not in PROPOSABLE:
        raise InvalidInput("this kind of record cannot be proposed", entity=ch.entity)
    spec = entities.get_spec(ch.entity)
    data = ch.data or {}
    for name in refs_in(data):
        if name not in known:
            raise InvalidInput(
                "reference to a record that is not proposed earlier in this set",
                code="unknown_ref",
                ref=name,
            )
    if data.get("personal"):
        raise InvalidInput("personal records cannot be proposed", field="personal")
    row = Change(
        library_id=library_id,
        op=ch.op,
        entity_type=ch.entity,
        reason=ch.reason,
        confidence=ch.confidence,
        evidence=ch.evidence,
        status="pending",
    )
    if ch.op == "create":
        if ch.id is not None:
            raise InvalidInput("a new record has no id yet", field="id")
        if not data:
            raise InvalidInput("data is required", field="data")
        if ch.ref is not None:
            if ch.ref in known:
                raise InvalidInput("reference name is already used", code="duplicate_ref")
            row.ref = ch.ref
        _parse(spec.create_schema, data)
        row.data = data
        return row

    if ch.id is None:
        raise InvalidInput("id is required", field="id")
    if ch.ref is not None:
        raise InvalidInput("only new records have a reference name", field="ref")
    target = entities.load(ctx, spec, library_id, ch.id)
    if ch.version is not None and ch.version != target.version:
        raise Conflict(
            "record was changed; read it again", code="stale", current_version=target.version
        )
    if entities.owner_of(spec, target) is not None:
        # proposals are seen by the whole library
        raise InvalidInput("personal records cannot be proposed", field="personal")
    snapshot = spec.snapshot(ctx, target)
    row.entity_id = target.id
    row.base_version = target.version
    if ch.op == "delete":
        if data:
            raise InvalidInput("delete takes no data", field="data")
        row.before = snapshot
        return row
    if not data:
        raise InvalidInput("data is required", field="data")
    if ch.op == "move" and (ch.entity != "item" or not set(data) <= MOVE_FIELDS):
        raise InvalidInput(
            "move changes the shelf of a copy (item): shelf_id and shelf_position",
            code="invalid_move",
        )
    _parse(spec.update_schema, data)
    row.data = data
    row.before = {k: snapshot.get(k) for k in data}
    return row


@dataclass
class Proposed:
    change_set: ChangeSet
    changes: list[Change]
    repeated: bool = False  # the same idempotency key was used before


def propose(
    ctx: Ctx,
    library_id: uuid.UUID,
    changes: list[ChangeIn],
    *,
    change_set_id: uuid.UUID | None = None,
    title: str | None = None,
    summary: str | None = None,
    client_name: str | None = None,
    call_key: str | None = None,
) -> Proposed:
    """Store proposed changes; nothing in the library changes.

    Every change is validated by applying the whole set in a rolled-back savepoint,
    so a proposal that could never be approved is refused right away.
    """
    ctx.require(library_id, Role.editor)
    user_id = ctx.actor.user_id
    if user_id is None:
        raise Forbidden("proposals need a user")
    if not changes:
        raise InvalidInput("no changes", field="changes")
    if len(changes) > MAX_PER_CALL:
        raise InvalidInput("too many changes in one call", limit=MAX_PER_CALL)

    if call_key:
        earlier = list(
            ctx.db.scalars(
                select(Change)
                .join(ChangeSet, ChangeSet.id == Change.change_set_id)
                .where(
                    Change.library_id == library_id,
                    Change.call_key == call_key,
                    ChangeSet.created_by_user_id == user_id,
                )
                .order_by(Change.position)
            )
        )
        if earlier:
            cs = ctx.db.get(ChangeSet, earlier[0].change_set_id)
            assert cs is not None
            return Proposed(cs, earlier, repeated=True)

    if change_set_id is not None:
        cs = _load_set(ctx, library_id, change_set_id)
        if cs.created_by_user_id != user_id:
            raise Forbidden("only the author can add to a change set")
        if cs.status == "done":
            raise Conflict("change set is closed", code="set_closed")
        existing = list(cs.changes)
    else:
        if not title or not title.strip():
            raise InvalidInput("a new change set needs a title", field="title")
        cs = None
        existing = []
    if len(existing) + len(changes) > MAX_PER_SET:
        raise InvalidInput("too many changes in one change set", limit=MAX_PER_SET)

    known = {
        r.ref: r for r in existing if r.ref and r.status not in ("rejected", "withdrawn", "expired")
    }
    rows: list[Change] = []
    for i, ch in enumerate(changes):
        try:
            row = _prepare(ctx, library_id, ch, known)
        except ServiceError as exc:
            raise InvalidInput(
                str(exc), code=exc.code, **{**entities.jsonable(exc.details), "index": i}
            ) from exc
        if row.ref:
            known[row.ref] = row
        rows.append(row)

    undecided = [r for r in existing if r.status in UNDECIDED]
    errors = _dry_run(ctx, library_id, undecided + rows, _ref_ids(existing))
    for pos, failure in errors.items():
        index = pos - len(undecided)
        if index >= 0:
            raise InvalidInput(
                str(failure),
                code=failure.code,
                **{**entities.jsonable(failure.details), "index": index},
            )

    if cs is None:
        cs = ChangeSet(
            library_id=library_id,
            title=title.strip()[:200] if title else "",
            summary=summary,
            source=ctx.actor.source,
            client_name=client_name,
            created_by_user_id=user_id,
        )
        ctx.db.add(cs)
        ctx.db.flush()
    position = max((r.position for r in existing), default=-1) + 1
    all_rows = existing + rows
    for row in rows:
        row.change_set_id = cs.id
        row.position = position
        row.call_key = call_key
        position += 1
        row.warnings = _warnings(ctx, library_id, row, all_rows) or None
        ctx.db.add(row)
    ctx.db.flush()
    ctx.db.refresh(cs)
    _refresh_status(cs)
    return Proposed(cs, rows)


def withdraw(ctx: Ctx, library_id: uuid.UUID, change_ids: list[uuid.UUID]) -> list[Change]:
    """The author takes back undecided proposals."""
    ctx.require(library_id, Role.editor)
    rows = _load_changes(ctx, library_id, change_ids)
    for row in rows:
        cs = ctx.db.get(ChangeSet, row.change_set_id)
        if cs is None or cs.created_by_user_id != ctx.actor.user_id:
            raise Forbidden("only the author can withdraw a proposal")
        if row.status not in UNDECIDED:
            raise Conflict("proposal was already decided", code="decided", change_id=str(row.id))
        row.status = "withdrawn"
        row.decided_at = utcnow()
        row.decided_by_user_id = ctx.actor.user_id
    _refresh_sets(ctx, rows)
    return rows


# ---------------------------------------------------------------- deciding


def _load_changes(ctx: Ctx, library_id: uuid.UUID, change_ids: list[uuid.UUID]) -> list[Change]:
    if not change_ids:
        raise InvalidInput("no changes selected", field="change_ids")
    if len(change_ids) > MAX_PER_SET:
        raise InvalidInput("too many changes", limit=MAX_PER_SET)
    rows = list(
        ctx.db.scalars(
            select(Change).where(Change.id.in_(change_ids), Change.library_id == library_id)
        )
    )
    if len(rows) != len(set(change_ids)):
        raise NotFound("change not found")
    sets = {r.change_set_id: ctx.db.get(ChangeSet, r.change_set_id) for r in rows}
    order = {k: (v.created_at, v.id) if v else (utcnow(), k) for k, v in sets.items()}
    rows.sort(key=lambda r: (order[r.change_set_id], r.position))
    return rows


def _refresh_sets(ctx: Ctx, rows: list[Change]) -> None:
    ctx.db.flush()
    for set_id in {r.change_set_id for r in rows}:
        cs = ctx.db.get(ChangeSet, set_id)
        if cs is not None:
            ctx.db.refresh(cs)
            _refresh_status(cs)


@dataclass
class Decision:
    applied: list[Change] = field(default_factory=list)
    conflicts: list[Change] = field(default_factory=list)
    history_group_id: uuid.UUID | None = None


def approve(
    ctx: Ctx,
    library_id: uuid.UUID,
    change_ids: list[uuid.UUID],
    *,
    overrides: dict[uuid.UUID, dict[str, Any]] | None = None,
    force: bool = False,
    comment: str | None = None,
) -> Decision:
    """Apply proposals in one operation (one undoable history group).

    Changes whose record was edited since the proposal become ``conflict`` and are
    skipped unless ``force``. If any change cannot be applied, nothing is.
    """
    ctx.require(library_id, Role.manager)
    overrides = overrides or {}
    rows = _load_changes(ctx, library_id, change_ids)
    for row in rows:
        if row.status not in UNDECIDED:
            raise Conflict("proposal was already decided", code="decided", change_id=str(row.id))
    unknown = set(overrides) - {r.id for r in rows}
    if unknown:
        raise InvalidInput("changed data for a change that is not selected", field="overrides")

    batch = {r.id for r in rows}
    by_set: dict[uuid.UUID, list[Change]] = {}
    for row in rows:
        if row.change_set_id not in by_set:
            cs = ctx.db.get(ChangeSet, row.change_set_id)
            by_set[row.change_set_id] = list(cs.changes) if cs else []

    result = Decision()
    to_apply: list[Change] = []
    for row in rows:
        data = overrides.get(row.id, row.data or {})
        siblings = {r.ref: r for r in by_set[row.change_set_id] if r.ref}
        for name in refs_in(data):
            dep = siblings.get(name)
            if dep is None or not (dep.status in APPLIED or dep.id in batch):
                raise InvalidInput(
                    "the change depends on a proposed record that is not approved",
                    code="dependency",
                    change_id=str(row.id),
                    ref=name,
                )
        if row.op != "create":
            target = _target(ctx, library_id, row)
            if target is None or (target.version != row.base_version and not force):
                row.status = "conflict"
                result.conflicts.append(row)
                continue
        to_apply.append(row)

    skipped = {r.ref for r in result.conflicts if r.ref}
    apply_ctx = Ctx(
        db=ctx.db,
        actor=Actor(
            user_id=ctx.actor.user_id, source="mcp", is_instance_admin=ctx.actor.is_instance_admin
        ),
    )
    ids: dict[str, uuid.UUID] = {}
    for rows_of_set in by_set.values():
        ids.update(_ref_ids(rows_of_set))
    now = utcnow()
    for row in to_apply:
        override = overrides.get(row.id)
        if refs_in(override if override is not None else row.data or {}) & skipped:
            raise InvalidInput(
                "the change depends on a proposal in conflict",
                code="dependency",
                change_id=str(row.id),
            )
        try:
            new_id = _apply(apply_ctx, library_id, row, ids, override)
        except ServiceError as exc:
            raise InvalidInput(
                str(exc),
                code="apply_failed",
                change_id=str(row.id),
                error=exc.code,
                details=entities.jsonable(exc.details),
            ) from exc
        if new_id is not None:
            row.entity_id = new_id
            if row.ref:
                ids[row.ref] = new_id
        row.status = "modified" if override is not None else "approved"
        row.applied_data = override
        row.decided_by_user_id = ctx.actor.user_id
        row.decided_at = now
        row.comment = comment
        row.history_group_id = apply_ctx.group_id
        result.applied.append(row)
    if result.applied:
        result.history_group_id = apply_ctx.group_id
    _refresh_sets(ctx, rows)
    return result


def reject(
    ctx: Ctx, library_id: uuid.UUID, change_ids: list[uuid.UUID], *, comment: str | None = None
) -> list[Change]:
    ctx.require(library_id, Role.manager)
    rows = _load_changes(ctx, library_id, change_ids)
    now = utcnow()
    for row in rows:
        if row.status not in UNDECIDED:
            raise Conflict("proposal was already decided", code="decided", change_id=str(row.id))
        row.status = "rejected"
        row.decided_by_user_id = ctx.actor.user_id
        row.decided_at = now
        row.comment = comment
    _refresh_sets(ctx, rows)
    return rows


# ---------------------------------------------------------------- reading


# Changes at or above this confidence count as "confident" in the list filter.
CONFIDENT = 0.9


def list_sets(
    ctx: Ctx,
    library_id: uuid.UUID,
    *,
    status: str | None = None,
    entity_type: str | None = None,
    client: str | None = None,
    confidence: Literal["high", "low"] | None = None,
    limit: int = 100,
    expire_days: int | None = None,
) -> list[ChangeSet]:
    """Change sets, newest first, optionally filtered.

    ``entity_type`` keeps sets with a change of that kind of record; ``client``
    the sets from that MCP client; ``confidence`` "high" the sets whose every
    change is at least CONFIDENT sure, "low" those with any change below it
    (or with no confidence given).
    """
    ctx.require(library_id, Role.viewer)
    if expire_days:
        expire_old(ctx, library_id, expire_days)
    stmt = select(ChangeSet).where(ChangeSet.library_id == library_id)
    if status == "open":
        stmt = stmt.where(ChangeSet.status.in_(("pending", "partial")))
    elif status:
        stmt = stmt.where(ChangeSet.status == status)
    in_set = Change.change_set_id == ChangeSet.id
    if entity_type:
        stmt = stmt.where(
            select(Change.id).where(in_set, Change.entity_type == entity_type).exists()
        )
    if client:
        stmt = stmt.where(ChangeSet.client_name == client)
    if confidence:
        unsure = select(Change.id).where(
            in_set, or_(Change.confidence.is_(None), Change.confidence < CONFIDENT)
        )
        stmt = stmt.where(~unsure.exists() if confidence == "high" else unsure.exists())
    stmt = stmt.order_by(ChangeSet.created_at.desc()).limit(max(1, min(limit, 500)))
    return list(ctx.db.scalars(stmt))


def facets(ctx: Ctx, library_id: uuid.UUID) -> tuple[list[str], list[str]]:
    """The kinds of records and the clients that occur in the library's proposals."""
    ctx.require(library_id, Role.viewer)
    types = ctx.db.scalars(
        select(Change.entity_type)
        .join(ChangeSet, Change.change_set_id == ChangeSet.id)
        .where(ChangeSet.library_id == library_id)
        .distinct()
        .order_by(Change.entity_type)
    )
    clients = ctx.db.scalars(
        select(ChangeSet.client_name)
        .where(ChangeSet.library_id == library_id, ChangeSet.client_name.is_not(None))
        .distinct()
        .order_by(ChangeSet.client_name)
    )
    return list(types), [c for c in clients if c]


def get_set(ctx: Ctx, library_id: uuid.UUID, set_id: uuid.UUID) -> ChangeSet:
    return _load_set(ctx, library_id, set_id)


def pending_count(ctx: Ctx, library_id: uuid.UUID) -> int:
    ctx.require(library_id, Role.viewer)
    return len(
        list(
            ctx.db.scalars(
                select(Change.id).where(
                    Change.library_id == library_id, Change.status.in_(UNDECIDED)
                )
            )
        )
    )


def counts(cs: ChangeSet) -> dict[str, int]:
    out: dict[str, int] = {}
    for c in cs.changes:
        out[c.status] = out.get(c.status, 0) + 1
    return out


@dataclass
class ChangeState:
    """A change together with the current state of its record."""

    change: Change
    label: str
    hidden: bool  # somebody else's personal record: its content stays with them
    current: dict[str, Any] | None
    current_version: int | None
    conflict: bool
    stale: bool
    depends_on: list[str]


def _label(ctx: Ctx, entity: str, data: dict[str, Any] | None) -> str:
    data = data or {}
    for key in ("title", "name"):
        if isinstance(data.get(key), str):
            return str(data[key])
    try:
        if entity == "item" and data.get("edition_id"):
            edition = ctx.db.get(Edition, uuid.UUID(str(data["edition_id"])))
            if edition is not None:
                if edition.title:
                    return edition.title
                work = ctx.db.get(Work, edition.works[0].work_id) if edition.works else None
                return work.title if work else ""
        if entity in ("reading", "wish", "note") and data.get("work_id"):
            work = ctx.db.get(Work, uuid.UUID(str(data["work_id"])))
            return work.title if work else ""
        if entity == "loan" and data.get("item_id"):
            item = ctx.db.get(Item, uuid.UUID(str(data["item_id"])))
            return _label(ctx, "item", {"edition_id": item.edition_id}) if item else ""
    except ValueError:
        return ""
    return ""


def describe(ctx: Ctx, library_id: uuid.UUID, row: Change) -> ChangeState:
    spec = entities.get_spec(row.entity_type)
    target = _target(ctx, library_id, row)
    # The record may have become somebody's personal one since it was proposed.
    owner = entities.owner_of(spec, target) if target is not None else None
    hidden = owner is not None and owner != ctx.actor.user_id
    current = spec.snapshot(ctx, target) if target is not None and not hidden else None
    stale = row.created_at < utcnow() - timedelta(days=STALE_DAYS)
    conflict = row.status == "conflict" or (
        row.status == "pending"
        and row.op != "create"
        and (target is None or target.version != row.base_version)
    )
    label = _label(ctx, row.entity_type, row.data if row.op == "create" else current or row.before)
    return ChangeState(
        change=row,
        label="" if hidden else label,
        hidden=hidden,
        current=current,
        current_version=target.version if target is not None else None,
        conflict=conflict,
        stale=stale and row.status in UNDECIDED,
        depends_on=sorted(refs_in(row.data)),
    )


def _uuids(value: Any, out: set[uuid.UUID]) -> None:
    if isinstance(value, str) and len(value) == 36:
        with contextlib.suppress(ValueError):
            out.add(uuid.UUID(value))
    elif isinstance(value, list):
        for v in value:
            _uuids(v, out)
    elif isinstance(value, dict):
        for v in value.values():
            _uuids(v, out)


def reference_labels(ctx: Ctx, library_id: uuid.UUID, states: list[ChangeState]) -> dict[str, str]:
    """Readable names for the ids that changes mention (shelves, people, authors...)."""
    ids: set[uuid.UUID] = set()
    for s in states:
        if s.change.entity_id is not None:
            ids.add(s.change.entity_id)
        for value in (
            s.change.data,
            s.change.applied_data,
            s.change.before,
            s.current,
            s.change.warnings,
        ):
            _uuids(value, ids)
    if not ids:
        return {}
    out: dict[str, str] = {}
    for p in browse.shelf_paths(ctx, library_id, ids):
        out[str(p.shelf_id)] = f"{p.room} › {p.bookcase} › {p.shelf}"
    for model, attr in (
        (Work, "title"),
        (Creator, "name"),
        (Series, "name"),
        (Person, "name"),
        (Room, "name"),
        (Bookcase, "name"),
        (WorkList, "name"),
    ):
        rows = ctx.db.execute(
            select(model.id, getattr(model, attr)).where(
                model.library_id == library_id, model.id.in_(ids)
            )
        )
        out.update({str(i): str(label) for i, label in rows})
    for edition in ctx.db.scalars(
        select(Edition).where(Edition.library_id == library_id, Edition.id.in_(ids))
    ):
        out[str(edition.id)] = _label(ctx, "item", {"edition_id": str(edition.id)})
    for item in ctx.db.scalars(select(Item).where(Item.library_id == library_id, Item.id.in_(ids))):
        out[str(item.id)] = _label(ctx, "item", {"edition_id": str(item.edition_id)})
    return out
