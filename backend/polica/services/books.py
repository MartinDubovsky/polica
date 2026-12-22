"""Add a book in one step: creators, series, work, edition, cover and item.

Used by the "scan ISBN / search and add" flow. Everything is created through the
generic write path, so the whole operation is one undoable history group.
"""

import uuid
from collections.abc import Callable
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError
from sqlalchemy import select

from polica.genres import Genre
from polica.models import Edition, Item, Series
from polica.services import entities
from polica.services.catalog import (
    CREATOR,
    EDITION,
    ITEM,
    SERIES,
    WORK,
    Audience,
    EditionCreate,
    ItemCreate,
    Lang,
    Str300,
    Str500,
    Subject,
    Text,
    Year,
    find_creator_by_name,
)
from polica.services.context import Ctx, Role
from polica.services.errors import InvalidInput
from polica.text import fold

CoverFetcher = Callable[[str], uuid.UUID | None]


class NewWork(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Str500
    subtitle: Str500 | None = None
    authors: Annotated[list[Str300], Field(max_length=20)] = Field(default_factory=list)
    original_title: Str500 | None = None
    original_language: Lang | None = None
    first_published_year: Year | None = None
    description: Text | None = None
    audience: Audience | None = None
    genres: Annotated[list[Genre], Field(max_length=10)] = Field(default_factory=list)
    subjects: Annotated[list[Subject], Field(max_length=50)] = Field(default_factory=list)
    series_name: Str300 | None = None
    series_position: Annotated[float, Field(ge=0, le=100000)] | None = None
    external_links: Annotated[list[str], Field(max_length=20)] = Field(default_factory=list)


class AddBook(BaseModel):
    model_config = ConfigDict(extra="forbid")

    work_id: uuid.UUID | None = None
    work: NewWork | None = None
    edition_id: uuid.UUID | None = None
    edition: dict[str, Any] | None = None  # fields of EditionCreate; "isbn" accepted
    cover_url: Annotated[str, StringConstraints(max_length=1000)] | None = None
    # an uploaded cover (a photo of the book); wins over cover_url
    cover_id: uuid.UUID | None = None
    item: dict[str, Any] | None = None  # fields of ItemCreate


class AddedBook(BaseModel):
    work_id: uuid.UUID
    edition_id: uuid.UUID
    item_id: uuid.UUID | None
    group_id: uuid.UUID


def _series_by_name(ctx: Ctx, library_id: uuid.UUID, name: str) -> uuid.UUID:
    key = fold(name)
    for s in ctx.db.scalars(
        select(Series).where(Series.library_id == library_id, Series.deleted_at.is_(None))
    ):
        if fold(s.name) == key:
            return s.id
    return entities.create(ctx, SERIES, library_id, {"name": name}).id  # type: ignore[no-any-return]


def _creator_id(ctx: Ctx, library_id: uuid.UUID, name: str) -> uuid.UUID:
    existing = find_creator_by_name(ctx, library_id, name)
    if existing:
        return existing.id
    return entities.create(ctx, CREATOR, library_id, {"name": name}).id  # type: ignore[no-any-return]


def add_book(
    ctx: Ctx, library_id: uuid.UUID, payload: AddBook, *, fetch_cover: CoverFetcher | None = None
) -> AddedBook:
    ctx.require(library_id, Role.editor)
    given = [payload.edition_id, payload.work_id, payload.work]
    if sum(v is not None for v in given) != 1:
        raise InvalidInput("give one of edition_id, work_id or work", code="work_required")

    # Work
    if payload.edition_id is not None:
        edition_obj = entities.load(ctx, EDITION, library_id, payload.edition_id)
        work_id = edition_obj.works[0].work_id
    elif payload.work_id is not None:
        work_id = entities.load(ctx, WORK, library_id, payload.work_id).id
    else:
        assert payload.work is not None
        w = payload.work
        data: dict[str, Any] = w.model_dump(
            exclude={"authors", "series_name"}, exclude_none=True, exclude_defaults=True
        )
        data["title"] = w.title
        data["contributors"] = [
            {"creator_id": _creator_id(ctx, library_id, name), "role": "author"}
            for name in dict.fromkeys(w.authors)
        ]
        if w.series_name:
            data["series_id"] = _series_by_name(ctx, library_id, w.series_name)
        work_id = entities.create(ctx, WORK, library_id, data).id

    # Edition
    if payload.edition_id is not None:
        edition_id = payload.edition_id
    else:
        edition_data = dict(payload.edition or {"format": "print_book"})
        edition_data["work_ids"] = [work_id]
        if "isbn" in edition_data:
            edition_data["isbn13"] = edition_data.pop("isbn")
        try:
            EditionCreate.model_validate(edition_data)
        except ValidationError as exc:
            raise InvalidInput("invalid edition", errors=exc.errors(include_url=False)) from exc
        if payload.cover_id and "cover_id" not in edition_data:
            edition_data["cover_id"] = payload.cover_id
        if payload.cover_url and fetch_cover and "cover_id" not in edition_data:
            cover_id = fetch_cover(payload.cover_url)
            if cover_id:
                edition_data["cover_id"] = cover_id
        edition: Edition = entities.create(ctx, EDITION, library_id, edition_data)
        edition_id = edition.id

    # Item (optional: a book can be catalogued without being owned, e.g. a wish)
    item_id = None
    if payload.item is not None:
        item_data = dict(payload.item)
        item_data["edition_id"] = edition_id
        try:
            ItemCreate.model_validate(item_data)
        except ValidationError as exc:
            raise InvalidInput("invalid item", errors=exc.errors(include_url=False)) from exc
        item: Item = entities.create(ctx, ITEM, library_id, item_data)
        item_id = item.id

    return AddedBook(work_id=work_id, edition_id=edition_id, item_id=item_id, group_id=ctx.group_id)
