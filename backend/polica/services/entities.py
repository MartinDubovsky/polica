"""Generic write path for library content.

Every create / update / delete / restore of library content goes through this
module. It enforces:

* membership and role (``Ctx.require``),
* that referenced records belong to the same library and are not deleted,
* optimistic concurrency (the caller sends the version it edited),
* soft delete,
* a history entry per change, grouped by operation, which makes undo possible.

Entity-specific behaviour (nested lists, dependants) is configured per
``EntitySpec``. The same specs will back MCP proposals (milestone M5).
"""

import uuid
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ValidationError
from sqlalchemy import func, inspect, select
from sqlalchemy.orm import Session

from polica.db import Base, utcnow
from polica.models import HistoryEntry
from polica.services.context import Ctx, Role
from polica.services.errors import Conflict, InvalidInput, NotFound

Snapshot = dict[str, Any]


def jsonable(value: Any) -> Any:
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, list):
        return [jsonable(v) for v in value]
    if isinstance(value, dict):
        return {k: jsonable(v) for k, v in value.items()}
    return value


@dataclass(frozen=True)
class Reference:
    """A field that points at another entity in the same library."""

    entity: str
    many: bool = False  # the field is a list of ids


@dataclass
class EntitySpec:
    name: str
    model: type[Base]
    create_schema: type[BaseModel]
    update_schema: type[BaseModel]
    write_role: Role = Role.editor
    references: dict[str, Reference] = field(default_factory=dict)
    # Custom handling of keys that are not plain columns (nested lists).
    nested_snapshot: Callable[[Ctx, Any], Snapshot] | None = None
    nested_apply: Callable[[Ctx, Any, dict[str, Any]], None] | None = None
    nested_references: Callable[[dict[str, Any]], Iterable[tuple[str, Any]]] | None = None
    # Extra checks on parsed input (e.g. media ownership); ``obj`` is None on create.
    validate: Callable[[Ctx, uuid.UUID, dict[str, Any], Any], None] | None = None
    # Records that block deletion (entity name, count) or are deleted with it.
    in_use: Callable[[Ctx, Any], list[tuple[str, int]]] | None = None
    dependants: Callable[[Ctx, Any], list[tuple["EntitySpec", Any]]] | None = None

    @property
    def fields(self) -> list[str]:
        return list(self.update_schema.model_fields)

    def column_fields(self) -> list[str]:
        cols = {c.key for c in inspect(self.model).column_attrs}
        return [f for f in self.fields if f in cols]

    def snapshot(self, ctx: Ctx, obj: Any) -> Snapshot:
        data = {f: jsonable(getattr(obj, f)) for f in self.column_fields()}
        if self.nested_snapshot:
            data.update(jsonable(self.nested_snapshot(ctx, obj)))
        return data


REGISTRY: dict[str, EntitySpec] = {}


def register(spec: EntitySpec) -> EntitySpec:
    REGISTRY[spec.name] = spec
    return spec


def get_spec(name: str) -> EntitySpec:
    try:
        return REGISTRY[name]
    except KeyError:
        raise InvalidInput("unknown entity type", entity=name) from None


# ---------------------------------------------------------------- reading


def load(
    ctx: Ctx,
    spec: EntitySpec,
    library_id: uuid.UUID,
    entity_id: uuid.UUID,
    *,
    include_deleted: bool = False,
) -> Any:
    ctx.require(library_id, Role.viewer)
    obj = ctx.db.get(spec.model, entity_id)
    if obj is None or obj.library_id != library_id:  # type: ignore[attr-defined]
        raise NotFound(f"{spec.name} not found", entity=spec.name)
    if obj.deleted_at is not None and not include_deleted:  # type: ignore[attr-defined]
        raise NotFound(f"{spec.name} not found", entity=spec.name)
    return obj


def list_page(
    ctx: Ctx,
    spec: EntitySpec,
    library_id: uuid.UUID,
    *,
    limit: int = 50,
    after: uuid.UUID | None = None,
    deleted: bool = False,
) -> list[Any]:
    """Keyset pagination by id (ids are time-ordered UUIDv7)."""
    ctx.require(library_id, Role.viewer)
    model: Any = spec.model
    stmt = select(model).where(model.library_id == library_id)
    stmt = stmt.where(model.deleted_at.is_not(None) if deleted else model.deleted_at.is_(None))
    if after is not None:
        stmt = stmt.where(model.id > after)
    stmt = stmt.order_by(model.id).limit(max(1, min(limit, 500)))
    return list(ctx.db.scalars(stmt))


# ---------------------------------------------------------------- validation


def _check_reference(
    ctx: Ctx, library_id: uuid.UUID, field_name: str, ref: str, value: Any
) -> None:
    if value is None:
        return
    if isinstance(value, str):  # values coming from history snapshots
        try:
            value = uuid.UUID(value)
        except ValueError:
            raise InvalidInput("invalid reference", field=field_name) from None
    target = get_spec(ref)
    obj = ctx.db.get(target.model, value)
    if (
        obj is None
        or obj.library_id != library_id  # type: ignore[attr-defined]
        or obj.deleted_at is not None  # type: ignore[attr-defined]
    ):
        raise InvalidInput("referenced record not found", field=field_name, entity=ref)


def _validate_refs(ctx: Ctx, spec: EntitySpec, library_id: uuid.UUID, data: dict[str, Any]) -> None:
    for name, ref in spec.references.items():
        if name not in data:
            continue
        values = data[name] if ref.many else [data[name]]
        for value in values or []:
            _check_reference(ctx, library_id, name, ref.entity, value)
    if spec.nested_references:
        for ref_entity, value in spec.nested_references(data):
            _check_reference(ctx, library_id, ref_entity, ref_entity, value)


def _parse(schema: type[BaseModel], data: dict[str, Any], *, partial: bool) -> dict[str, Any]:
    """Validate input. ``partial`` keeps only top-level fields the caller sent (PATCH);
    nested values are always complete (defaults included)."""
    try:
        model = schema.model_validate(data)
    except ValidationError as exc:
        raise InvalidInput("invalid data", errors=exc.errors(include_url=False)) from exc
    full = model.model_dump()
    if not partial:
        return full
    return {k: full[k] for k in model.model_fields_set}


def _apply(ctx: Ctx, spec: EntitySpec, obj: Any, data: dict[str, Any]) -> None:
    cols = set(spec.column_fields())
    nested = {k: v for k, v in data.items() if k not in cols}
    for key, value in data.items():
        if key in cols:
            setattr(obj, key, value)
    if nested:
        if not spec.nested_apply:
            raise InvalidInput("unsupported fields", fields=sorted(nested))
        spec.nested_apply(ctx, obj, nested)


# ---------------------------------------------------------------- history


def _record(
    ctx: Ctx,
    spec: EntitySpec,
    library_id: uuid.UUID,
    entity_id: uuid.UUID,
    action: str,
    before: Snapshot | None,
    after: Snapshot | None,
    revert_of: uuid.UUID | None = None,
) -> HistoryEntry:
    entry = HistoryEntry(
        library_id=library_id,
        group_id=ctx.group_id,
        actor_user_id=ctx.actor.user_id,
        source=ctx.actor.source,
        action=action,
        entity_type=spec.name,
        entity_id=entity_id,
        before=before,
        after=after,
        revert_of=revert_of,
    )
    ctx.db.add(entry)
    return entry


# ---------------------------------------------------------------- writing


def create(
    ctx: Ctx,
    spec: EntitySpec,
    library_id: uuid.UUID,
    data: dict[str, Any],
    *,
    revert_of: uuid.UUID | None = None,
) -> Any:
    ctx.require(library_id, spec.write_role)
    clean = _parse(spec.create_schema, data, partial=False)
    _validate_refs(ctx, spec, library_id, clean)
    if spec.validate:
        spec.validate(ctx, library_id, clean, None)
    obj = spec.model(library_id=library_id)
    ctx.db.add(obj)
    _apply(ctx, spec, obj, clean)
    ctx.db.flush()
    _record(ctx, spec, library_id, obj.id, "create", None, spec.snapshot(ctx, obj), revert_of)  # type: ignore[attr-defined]
    return obj


def update(
    ctx: Ctx,
    spec: EntitySpec,
    library_id: uuid.UUID,
    entity_id: uuid.UUID,
    data: dict[str, Any],
    *,
    expected_version: int | None,
    revert_of: uuid.UUID | None = None,
) -> Any:
    ctx.require(library_id, spec.write_role)
    obj = load(ctx, spec, library_id, entity_id)
    if expected_version is not None and obj.version != expected_version:
        raise Conflict("record was changed", current_version=obj.version)
    clean = _parse(spec.update_schema, data, partial=True)
    _validate_refs(ctx, spec, library_id, clean)
    if spec.validate:
        spec.validate(ctx, library_id, clean, obj)
    before = spec.snapshot(ctx, obj)
    _apply(ctx, spec, obj, clean)
    ctx.db.flush()
    after = spec.snapshot(ctx, obj)
    changed = [k for k in after if before.get(k) != after.get(k)]
    if changed:
        _record(
            ctx,
            spec,
            library_id,
            obj.id,
            "update",
            {k: before.get(k) for k in changed},
            {k: after[k] for k in changed},
            revert_of,
        )
    return obj


def delete(
    ctx: Ctx,
    spec: EntitySpec,
    library_id: uuid.UUID,
    entity_id: uuid.UUID,
    *,
    expected_version: int | None,
    cascade: bool = False,
    revert_of: uuid.UUID | None = None,
) -> Any:
    """Soft delete (moves the record to trash)."""
    ctx.require(library_id, spec.write_role)
    obj = load(ctx, spec, library_id, entity_id)
    if expected_version is not None and obj.version != expected_version:
        raise Conflict("record was changed", current_version=obj.version)
    if spec.in_use:
        used = [(name, n) for name, n in spec.in_use(ctx, obj) if n]
        if used:
            raise Conflict("record is in use", code="in_use", used_by=dict(used))
    if spec.dependants:
        deps = spec.dependants(ctx, obj)
        if deps and not cascade:
            counts: dict[str, int] = {}
            for dep_spec, _ in deps:
                counts[dep_spec.name] = counts.get(dep_spec.name, 0) + 1
            raise Conflict("record has dependants", code="has_dependants", dependants=counts)
        for dep_spec, dep in deps:
            delete(ctx, dep_spec, library_id, dep.id, expected_version=None, cascade=True)
    before = spec.snapshot(ctx, obj)
    obj.deleted_at = utcnow()
    ctx.db.flush()
    _record(ctx, spec, library_id, obj.id, "delete", before, None, revert_of)
    return obj


def restore(
    ctx: Ctx,
    spec: EntitySpec,
    library_id: uuid.UUID,
    entity_id: uuid.UUID,
    *,
    revert_of: uuid.UUID | None = None,
) -> Any:
    ctx.require(library_id, spec.write_role)
    obj = load(ctx, spec, library_id, entity_id, include_deleted=True)
    if obj.deleted_at is None:
        return obj
    # References may point at records that were deleted meanwhile.
    snap = spec.snapshot(ctx, obj)
    _validate_refs(ctx, spec, library_id, {k: v for k, v in snap.items() if k in spec.references})
    obj.deleted_at = None
    ctx.db.flush()
    _record(ctx, spec, library_id, obj.id, "restore", None, spec.snapshot(ctx, obj), revert_of)
    return obj


# ---------------------------------------------------------------- undo


def history_for(
    ctx: Ctx,
    library_id: uuid.UUID,
    *,
    entity_type: str | None = None,
    entity_id: uuid.UUID | None = None,
    limit: int = 100,
    before: datetime | None = None,
) -> list[HistoryEntry]:
    ctx.require(library_id, Role.viewer)
    stmt = select(HistoryEntry).where(HistoryEntry.library_id == library_id)
    if entity_type:
        stmt = stmt.where(HistoryEntry.entity_type == entity_type)
    if entity_id:
        stmt = stmt.where(HistoryEntry.entity_id == entity_id)
    if before:
        stmt = stmt.where(HistoryEntry.at < before)
    stmt = stmt.order_by(HistoryEntry.id.desc()).limit(min(limit, 500))
    return list(ctx.db.scalars(stmt))


def revert_group(ctx: Ctx, library_id: uuid.UUID, group_id: uuid.UUID) -> uuid.UUID:
    """Undo all changes of one operation, newest first. Returns the new group id.

    Fails with ``Conflict`` if a record was changed after the operation.
    """
    ctx.require(library_id, Role.editor)
    entries = list(
        ctx.db.scalars(
            select(HistoryEntry)
            .where(HistoryEntry.library_id == library_id, HistoryEntry.group_id == group_id)
            .order_by(HistoryEntry.id.desc())
        )
    )
    if not entries:
        raise NotFound("operation not found")
    if any(e.reverted_by is not None for e in entries):
        raise Conflict("operation already reverted", code="already_reverted")
    for entry in entries:
        spec = get_spec(entry.entity_type)
        _revert_entry(ctx, spec, library_id, entry)
        entry.reverted_by = ctx.group_id
    ctx.db.flush()
    return ctx.group_id


def _revert_entry(ctx: Ctx, spec: EntitySpec, library_id: uuid.UUID, entry: HistoryEntry) -> None:
    obj = load(ctx, spec, library_id, entry.entity_id, include_deleted=True)
    if entry.action in ("create", "restore"):
        if obj.deleted_at is None:
            _require_unchanged(ctx, spec, obj, entry.after or {})
            delete(ctx, spec, library_id, obj.id, expected_version=None, revert_of=entry.id)
    elif entry.action == "delete":
        if obj.deleted_at is not None:
            restore(ctx, spec, library_id, obj.id, revert_of=entry.id)
    elif entry.action == "update":
        if obj.deleted_at is not None:
            raise Conflict("record is deleted", code="revert_conflict", entity=spec.name)
        _require_unchanged(ctx, spec, obj, entry.after or {})
        update(
            ctx,
            spec,
            library_id,
            obj.id,
            entry.before or {},
            expected_version=None,
            revert_of=entry.id,
        )


def _require_unchanged(ctx: Ctx, spec: EntitySpec, obj: Any, expected: Snapshot) -> None:
    current = spec.snapshot(ctx, obj)
    if any(current.get(k) != v for k, v in expected.items()):
        raise Conflict(
            "record was changed after this operation",
            code="revert_conflict",
            entity=spec.name,
            entity_id=str(obj.id),
        )


def count_where(db: Session, model: Any, *conditions: Any) -> int:
    return int(
        db.scalar(
            select(func.count()).select_from(model).where(model.deleted_at.is_(None), *conditions)
        )
        or 0
    )
