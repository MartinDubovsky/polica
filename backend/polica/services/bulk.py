"""Bulk operations on selected works. Each call is one undoable operation: every
change goes through the entity service with the same history group."""

import uuid
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from polica.genres import Genre
from polica.models import Edition, EditionWork, Item, Work
from polica.services import entities
from polica.services.catalog import ITEM, WORK, Audience, Subject
from polica.services.context import Ctx, Role
from polica.services.errors import InvalidInput
from polica.services.organize import change_list_works
from polica.text import fold

MAX_WORKS = 10_000


class WorkFields(BaseModel):
    """Fields set on every selected work. Unset fields are left alone."""

    model_config = ConfigDict(extra="forbid")

    audience: Audience | None = None
    series_id: uuid.UUID | None = None
    add_genres: Annotated[list[Genre], Field(max_length=10)] = Field(default_factory=list)
    remove_genres: Annotated[list[Genre], Field(max_length=50)] = Field(default_factory=list)
    add_subjects: Annotated[list[Subject], Field(max_length=20)] = Field(default_factory=list)
    remove_subjects: Annotated[list[Subject], Field(max_length=20)] = Field(default_factory=list)


class BulkRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    work_ids: Annotated[list[uuid.UUID], Field(min_length=1, max_length=MAX_WORKS)]
    action: Literal["trash", "add_to_list", "remove_from_list", "move", "set"]
    list_id: uuid.UUID | None = None
    # move: target shelf for the physical copies; null takes them off the shelf
    shelf_id: uuid.UUID | None = None
    fields: WorkFields | None = None


def _works(ctx: Ctx, library_id: uuid.UUID, ids: list[uuid.UUID]) -> list[Work]:
    unique = list(dict.fromkeys(ids))
    works = {
        w.id: w
        for w in ctx.db.scalars(
            select(Work).where(
                Work.id.in_(unique), Work.library_id == library_id, Work.deleted_at.is_(None)
            )
        )
    }
    if len(works) != len(unique):
        raise InvalidInput("referenced record not found", field="work_ids", entity="work")
    return [works[i] for i in unique]


def run(ctx: Ctx, library_id: uuid.UUID, req: BulkRequest) -> int:
    """Apply the action; returns the number of changed records."""
    ctx.require(library_id, Role.viewer)  # finer checks happen per record
    works = _works(ctx, library_id, req.work_ids)
    ids = [w.id for w in works]
    match req.action:
        case "trash":
            for w in works:
                entities.delete(ctx, WORK, library_id, w.id, expected_version=None, cascade=True)
            return len(works)
        case "add_to_list" | "remove_from_list":
            if req.list_id is None:
                raise InvalidInput("list is required", field="list_id")
            add = ids if req.action == "add_to_list" else None
            remove = ids if req.action == "remove_from_list" else None
            change_list_works(ctx, library_id, req.list_id, add=add, remove=remove)
            return len(ids)
        case "move":
            ctx.require(library_id, Role.editor)
            items = ctx.db.scalars(
                select(Item)
                .join(EditionWork, EditionWork.edition_id == Item.edition_id)
                .join(Edition, Edition.id == Item.edition_id)
                .where(
                    EditionWork.work_id.in_(ids),
                    Item.deleted_at.is_(None),
                    Edition.deleted_at.is_(None),
                    Item.kind == "physical",
                    Item.library_id == library_id,
                )
                .distinct()
            ).all()
            changed = 0
            for item in items:
                if item.shelf_id != req.shelf_id:
                    entities.update(
                        ctx,
                        ITEM,
                        library_id,
                        item.id,
                        {"shelf_id": req.shelf_id},
                        expected_version=None,
                    )
                    changed += 1
            return changed
        case "set":
            ctx.require(library_id, Role.editor)
            if req.fields is None:
                raise InvalidInput("fields are required", field="fields")
            return _set_fields(ctx, library_id, works, req.fields)
    raise InvalidInput("unknown action", field="action")  # pragma: no cover


def _set_fields(ctx: Ctx, library_id: uuid.UUID, works: list[Work], f: WorkFields) -> int:
    base = f.model_dump(include=f.model_fields_set & {"audience", "series_id"})
    add = {fold(s): s for s in f.add_subjects}
    remove = {fold(s) for s in f.remove_subjects}
    changed = 0
    for w in works:
        data = dict(base)
        if add or remove:
            subjects = {fold(s.name): s.name for s in w.subjects}
            subjects.update(add)
            for key in remove:
                subjects.pop(key, None)
            data["subjects"] = sorted(subjects.values())
        if f.add_genres or f.remove_genres:
            data["genres"] = sorted(
                ({g.genre for g in w.genres} | set(f.add_genres)) - set(f.remove_genres)
            )
        if data:
            before = w.version
            entities.update(ctx, WORK, library_id, w.id, data, expected_version=None)
            changed += w.version != before
    return changed
