"""Fill in books already in the library from Obálky knih.

For every edition with an ISBN: the readers' rating is refreshed; the cover, the
annotation (as the description), the table of contents and the link to the book
on obalkyknih.cz are added where the book has none. Nothing filled in by hand is
overwritten. Everything goes through the generic write path, as one undoable
operation.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import select

from polica.metadata.model import BookMetadata
from polica.models import Edition, EditionWork, Work
from polica.services import entities
from polica.services.catalog import EDITION, WORK
from polica.services.context import Ctx, Role

Records = Callable[[list[str]], dict[str, BookMetadata]]
"""Obálky knih records by ISBN-13 for one batch of ISBNs."""
CoverFetcher = Callable[[str], uuid.UUID | None]
Progress = Callable[[int, int], None]

BATCH = 10
SOURCE = "obalky_knih"
MAX_LINKS = 20


@dataclass
class Result:
    checked: int = 0  # editions with an ISBN that were looked up
    found: int = 0  # ... that Obálky knih knows
    updated: int = 0  # editions or works changed
    covers: int = 0
    ratings: int = 0
    descriptions: int = 0
    tocs: int = 0
    group_id: uuid.UUID | None = None


def editions_to_check(
    ctx: Ctx, library_id: uuid.UUID, work_ids: list[uuid.UUID] | None
) -> list[Edition]:
    q = select(Edition).where(
        Edition.library_id == library_id,
        Edition.deleted_at.is_(None),
        Edition.isbn13.is_not(None),
    )
    if work_ids is not None:
        q = q.where(
            Edition.id.in_(select(EditionWork.edition_id).where(EditionWork.work_id.in_(work_ids)))
        )
    return list(ctx.db.scalars(q.order_by(Edition.created_at)))


def run(
    ctx: Ctx,
    library_id: uuid.UUID,
    records: Records,
    fetch_cover: CoverFetcher,
    *,
    work_ids: list[uuid.UUID] | None = None,
    progress: Progress | None = None,
) -> Result:
    ctx.require(library_id, Role.editor)
    editions = editions_to_check(ctx, library_id, work_ids)
    result = Result(checked=len(editions))
    total = len(editions)
    for start in range(0, total, BATCH):
        batch = editions[start : start + BATCH]
        found = records([e.isbn13 for e in batch if e.isbn13])
        for edition in batch:
            meta = found.get(edition.isbn13 or "")
            if meta is not None:
                result.found += 1
                _apply(ctx, library_id, edition, meta, fetch_cover, result)
        if progress:
            progress(min(start + BATCH, total), total)
    if progress:
        progress(total, total)
    if result.updated:
        result.group_id = ctx.group_id
    return result


def _apply(
    ctx: Ctx,
    library_id: uuid.UUID,
    edition: Edition,
    meta: BookMetadata,
    fetch_cover: CoverFetcher,
    result: Result,
) -> None:
    data: dict[str, Any] = {}
    if meta.community_rating is not None and (
        edition.community_rating != meta.community_rating
        or edition.community_rating_count != meta.community_rating_count
    ):
        data |= {
            "community_rating": meta.community_rating,
            "community_rating_count": meta.community_rating_count,
            "community_rating_source": SOURCE,
        }
        result.ratings += 1
    if meta.toc_text and not edition.toc_text:
        data["toc_text"] = meta.toc_text
        result.tocs += 1
    if meta.toc_url and not edition.toc_url:
        data["toc_url"] = meta.toc_url
    if edition.cover_id is None:
        for url in meta.cover_urls:
            if cover_id := fetch_cover(url):
                data["cover_id"] = cover_id
                result.covers += 1
                break
    if data:
        entities.update(ctx, EDITION, library_id, edition.id, data, expected_version=None)
        result.updated += 1

    work = _first_work(ctx, edition)
    if work is None:
        return
    work_data: dict[str, Any] = {}
    if meta.description and not work.description and not edition.description:
        work_data["description"] = meta.description
        result.descriptions += 1
    links = [link for link in meta.links if link not in (work.external_links or [])]
    if links and len(work.external_links or []) + len(links) <= MAX_LINKS:
        work_data["external_links"] = [*(work.external_links or []), *links]
    if work_data:
        entities.update(ctx, WORK, library_id, work.id, work_data, expected_version=None)
        result.updated += 1


def _first_work(ctx: Ctx, edition: Edition) -> Work | None:
    if not edition.works:
        return None
    work = ctx.db.get(Work, edition.works[0].work_id)
    return work if work is not None and work.deleted_at is None else None
