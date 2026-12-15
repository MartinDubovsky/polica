"""Lists of works and saved views. Both can be shared in the library or personal."""

import uuid
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import select

from polica.models import ListEntry, SavedView, Work, WorkList
from polica.services import entities
from polica.services.context import Ctx, Role
from polica.services.entities import EntitySpec, apply_personal
from polica.services.errors import InvalidInput
from polica.services.filters import Group, parse

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Description = Annotated[str, StringConstraints(max_length=5000)]
Column = Annotated[str, StringConstraints(pattern=r"^[a-z_]{1,40}$")]
Sort = Literal["title", "added", "year", "author", "list", "community_rating"]
Mode = Literal["grid", "table"]

MAX_LIST = 10_000


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------- lists


class ListCreate(_In):
    name: Name
    description: Description | None = None
    personal: bool = False
    work_ids: Annotated[list[uuid.UUID], Field(max_length=MAX_LIST)] = Field(default_factory=list)


class ListUpdate(_In):
    name: Name | None = None
    description: Description | None = None
    personal: bool | None = None
    work_ids: Annotated[list[uuid.UUID], Field(max_length=MAX_LIST)] | None = None


def _list_snapshot(ctx: Ctx, obj: WorkList) -> dict[str, Any]:
    return {
        "personal": obj.owner_user_id is not None,
        "work_ids": [e.work_id for e in obj.entries],
    }


def _list_apply(ctx: Ctx, obj: WorkList, data: dict[str, Any]) -> None:
    apply_personal(ctx, LIST, obj, data)
    if data.get("work_ids") is not None:
        existing = {e.work_id: e for e in obj.entries}
        rows: list[ListEntry] = []
        seen: set[uuid.UUID] = set()
        for wid in data["work_ids"]:
            wid = uuid.UUID(str(wid))
            if wid in seen:
                continue
            seen.add(wid)
            row = existing.get(wid) or ListEntry(work_id=wid)
            row.position = len(rows)
            rows.append(row)
        obj.entries = rows


def _list_validate(ctx: Ctx, library_id: uuid.UUID, data: dict[str, Any], obj: Any) -> None:
    """New works must be live works of the library; works already on the list may have
    been deleted meanwhile and stay (they reappear when restored)."""
    if data.get("work_ids") is None:
        return
    present = {e.work_id for e in obj.entries} if obj is not None else set()
    new = {uuid.UUID(str(w)) for w in data["work_ids"]} - present
    if not new:
        return
    found = set(
        ctx.db.scalars(
            select(Work.id).where(
                Work.id.in_(new), Work.library_id == library_id, Work.deleted_at.is_(None)
            )
        )
    )
    if found != new:
        raise InvalidInput("referenced record not found", field="work_ids", entity="work")


LIST: EntitySpec = entities.register(
    EntitySpec(
        "list",
        WorkList,
        ListCreate,
        ListUpdate,
        write_role=Role.viewer,
        owner_field="owner_user_id",
        nested_snapshot=_list_snapshot,
        nested_apply=_list_apply,
        validate=_list_validate,
    )
)


def change_list_works(
    ctx: Ctx,
    library_id: uuid.UUID,
    list_id: uuid.UUID,
    *,
    add: list[uuid.UUID] | None = None,
    remove: list[uuid.UUID] | None = None,
) -> WorkList:
    """Add works to the end of a list and/or remove them (one history entry)."""
    obj: WorkList = entities.load(ctx, LIST, library_id, list_id)
    drop = set(remove or [])
    current = [e.work_id for e in obj.entries if e.work_id not in drop]
    present = set(current)
    current += [w for w in dict.fromkeys(add or []) if w not in present]
    if len(current) > MAX_LIST:
        raise InvalidInput("list too long", field="work_ids")
    return entities.update(  # type: ignore[no-any-return]
        ctx, LIST, library_id, list_id, {"work_ids": current}, expected_version=None
    )


def lists_of_work(ctx: Ctx, library_id: uuid.UUID, work_id: uuid.UUID) -> list[WorkList]:
    ctx.require(library_id, Role.viewer)
    return list(
        ctx.db.scalars(
            select(WorkList)
            .join(ListEntry, ListEntry.list_id == WorkList.id)
            .where(
                ListEntry.work_id == work_id,
                WorkList.library_id == library_id,
                WorkList.deleted_at.is_(None),
                (WorkList.owner_user_id.is_(None)) | (WorkList.owner_user_id == ctx.actor.user_id),
            )
            .order_by(WorkList.name)
        )
    )


# ---------------------------------------------------------------- views


class ViewCreate(_In):
    name: Name
    personal: bool = True
    filter: Group | None = None
    sort: Sort = "title"
    descending: bool = False
    mode: Mode = "grid"
    columns: Annotated[list[Column], Field(max_length=30)] = Field(default_factory=list)
    position: Annotated[int, Field(ge=0, le=10_000)] = 0


class ViewUpdate(_In):
    name: Name | None = None
    personal: bool | None = None
    filter: Group | None = None
    sort: Sort | None = None
    descending: bool | None = None
    mode: Mode | None = None
    columns: Annotated[list[Column], Field(max_length=30)] | None = None
    position: Annotated[int, Field(ge=0, le=10_000)] | None = None


def _view_validate(ctx: Ctx, library_id: uuid.UUID, data: dict[str, Any], obj: Any) -> None:
    if data.get("filter") is not None:
        parse(data["filter"])  # depth and size limits


def _view_apply(ctx: Ctx, obj: SavedView, data: dict[str, Any]) -> None:
    apply_personal(ctx, VIEW, obj, data)


VIEW: EntitySpec = entities.register(
    EntitySpec(
        "view",
        SavedView,
        ViewCreate,
        ViewUpdate,
        write_role=Role.viewer,
        owner_field="owner_user_id",
        nested_snapshot=lambda ctx, o: {"personal": o.owner_user_id is not None},
        nested_apply=lambda ctx, o, d: _view_apply(ctx, o, d),
        validate=_view_validate,
    )
)
