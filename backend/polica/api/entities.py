"""CRUD routes generated from the entity registry.

For each registered entity a typed set of routes is created under
``/libraries/{library_id}/<collection>``: list, get, create, update (PATCH with
``version``), delete (to trash) and restore. Response models are derived from
the entity's schemas, so the OpenAPI spec (and the generated TypeScript client)
stays typed.
"""

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, create_model

from polica.api.deps import CtxDep
from polica.services import (  # noqa: F401 (specs)
    catalog,
    entities,
    files,
    libraries,
    notes,
    organize,
    photos,
    reading,
)
from polica.services.entities import EntitySpec

COLLECTIONS = {
    "person": "people",
    "creator": "creators",
    "series": "series",
    "work": "works",
    "edition": "editions",
    "item": "items",
    "wish": "wishes",
    "room": "rooms",
    "bookcase": "bookcases",
    "shelf": "shelves",
    "list": "lists",
    "view": "views",
    "reading": "readings",
    "loan": "loans",
    "shelf_photo": "shelf-photos",
    "note": "notes",
    "file": "files",
}
# Created only by the app itself (a file needs its contents first).
NOT_CREATED = {"file"}


class Meta(BaseModel):
    model_config = ConfigDict(extra="ignore")

    id: uuid.UUID
    version: int
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None


def _camel(name: str) -> str:
    return "".join(p.capitalize() for p in name.split("_"))


def out_model(spec: EntitySpec) -> type[BaseModel]:
    """Response model: every field of the record, always present (null when empty)."""
    fields: dict[str, Any] = {}
    for name, f in spec.create_schema.model_fields.items():
        fields[name] = (f.annotation, ...)
    return create_model(f"{_camel(spec.name)}Out", __base__=Meta, **fields)


def to_out(model: type[BaseModel], spec: EntitySpec, ctx: Any, obj: Any) -> BaseModel:
    data = spec.snapshot(ctx, obj)
    data.update(
        id=obj.id,
        version=obj.version,
        created_at=obj.created_at,
        updated_at=obj.updated_at,
        deleted_at=obj.deleted_at,
    )
    return model.model_validate(data)


def build_router(spec: EntitySpec, collection: str) -> APIRouter:
    router = APIRouter(prefix="/libraries/{library_id}/" + collection, tags=[collection])
    Out = out_model(spec)
    Create = spec.create_schema
    Patch = create_model(
        f"{_camel(spec.name)}Patch", __base__=spec.update_schema, version=(int, ...)
    )
    Page = create_model(
        f"{_camel(spec.name)}Page",
        items=(list[Out], ...),  # type: ignore[valid-type]
        next_after=(uuid.UUID | None, None),
    )

    @router.get("", response_model=Page, name=f"list_{collection}")
    def list_(
        library_id: uuid.UUID,
        ctx: CtxDep,
        limit: int = Query(50, ge=1, le=500),
        after: uuid.UUID | None = None,
        deleted: bool = False,
    ) -> Any:
        rows = entities.list_page(ctx, spec, library_id, limit=limit, after=after, deleted=deleted)
        return Page(
            items=[to_out(Out, spec, ctx, r) for r in rows],
            next_after=rows[-1].id if len(rows) == limit else None,
        )

    @router.get("/{entity_id}", response_model=Out, name=f"get_{spec.name}")
    def get(library_id: uuid.UUID, entity_id: uuid.UUID, ctx: CtxDep) -> Any:
        obj = entities.load(ctx, spec, library_id, entity_id, include_deleted=True)
        return to_out(Out, spec, ctx, obj)

    if spec.name not in NOT_CREATED:

        @router.post("", response_model=Out, status_code=201, name=f"create_{spec.name}")
        def create(library_id: uuid.UUID, body: Create, ctx: CtxDep) -> Any:  # type: ignore[valid-type]
            data = body.model_dump(exclude_unset=True)  # type: ignore[attr-defined]
            obj = entities.create(ctx, spec, library_id, data)
            return to_out(Out, spec, ctx, obj)

    @router.patch("/{entity_id}", response_model=Out, name=f"update_{spec.name}")
    def update(library_id: uuid.UUID, entity_id: uuid.UUID, body: Patch, ctx: CtxDep) -> Any:
        data = body.model_dump(exclude_unset=True)
        version = data.pop("version")
        obj = entities.update(ctx, spec, library_id, entity_id, data, expected_version=version)
        return to_out(Out, spec, ctx, obj)

    @router.delete("/{entity_id}", status_code=204, name=f"delete_{spec.name}")
    def delete(
        library_id: uuid.UUID,
        entity_id: uuid.UUID,
        ctx: CtxDep,
        version: int | None = None,
        cascade: bool = False,
    ) -> None:
        entities.delete(ctx, spec, library_id, entity_id, expected_version=version, cascade=cascade)

    @router.post("/{entity_id}/restore", response_model=Out, name=f"restore_{spec.name}")
    def restore(library_id: uuid.UUID, entity_id: uuid.UUID, ctx: CtxDep) -> Any:
        obj = entities.restore(ctx, spec, library_id, entity_id)
        return to_out(Out, spec, ctx, obj)

    return router


def all_routers() -> list[APIRouter]:
    return [build_router(entities.get_spec(name), coll) for name, coll in COLLECTIONS.items()]
