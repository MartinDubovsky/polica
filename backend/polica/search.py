"""Full-text search over works (SQLite FTS5).

The index ``works_fts`` holds one row per live work: title, people (authors,
translators…), series, subjects and edition details (publisher, ISBN). Text is
stored folded (lower case, no diacritics, see ``polica.text.fold``) and queries
are folded the same way, so ``Lubica`` finds ``Ľubica``.

The index is kept up to date automatically: every ORM flush records which
works may have changed (also through a renamed author or series, or an edited
edition) and the rows are rebuilt just before the transaction commits. No write
path has to remember to update it.
"""

import re
import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable
from typing import Any

from sqlalchemy import Select, Uuid, column, event, func, select, table, text
from sqlalchemy.orm import Session, SessionTransaction

from polica import genres
from polica.models import (
    Creator,
    Edition,
    EditionContributor,
    EditionWork,
    Series,
    Work,
    WorkContributor,
    WorkGenre,
    WorkSubject,
)
from polica.text import fold

TABLE = "works_fts"
CREATE_SQL = (
    f"CREATE VIRTUAL TABLE IF NOT EXISTS {TABLE} USING fts5("
    "work_id UNINDEXED, library_id UNINDEXED, title, people, series, subjects, extra, "
    "contents, tokenize = 'unicode61')"
)
# Created by the migrations; there, its ranking is set so that a match in a table of
# contents counts less than one in the title or the names (bm25 weight 0.2).

_fts = table(TABLE, column("work_id", Uuid), column("library_id", Uuid))
_INFO_KEY = "polica_fts_dirty"
_TOKEN = re.compile(r"\w+", re.UNICODE)


# ---------------------------------------------------------------- querying


def query_terms(raw: str, limit: int = 12) -> list[str]:
    return _TOKEN.findall(fold(raw))[:limit]


def match_expression(raw: str) -> str | None:
    """FTS5 query: every term must match as a prefix (``"kniz"*  "babk"*``)."""
    terms = query_terms(raw)
    if not terms:
        return None
    return " ".join(f'"{t}"*' for t in terms)


def matching_works(library_id: uuid.UUID, raw: str) -> Select[Any] | None:
    """Ids of works in the library that match ``raw``, best match first."""
    expr = match_expression(raw)
    if expr is None:
        return None
    return (
        select(_fts.c.work_id)
        .where(_fts.c.library_id == library_id, text("works_fts MATCH :fts_q"))
        .params(fts_q=expr)
        .order_by(text("rank"))
    )


# ---------------------------------------------------------------- indexing


def _genres(db: Session, ids: list[uuid.UUID]) -> dict[uuid.UUID, list[str]]:
    found: dict[uuid.UUID, list[str]] = defaultdict(list)
    for wid, code in db.execute(
        select(WorkGenre.work_id, WorkGenre.genre).where(WorkGenre.work_id.in_(ids))
    ):
        found[wid].append(code)
    return found


def _rows(db: Session, work_ids: list[uuid.UUID]) -> list[dict[str, Any]]:
    works = list(db.scalars(select(Work).where(Work.id.in_(work_ids), Work.deleted_at.is_(None))))
    if not works:
        return []
    ids = [w.id for w in works]
    people: dict[uuid.UUID, list[str]] = defaultdict(list)
    for wid, name in db.execute(
        select(WorkContributor.work_id, Creator.name)
        .join(Creator, Creator.id == WorkContributor.creator_id)
        .where(WorkContributor.work_id.in_(ids))
    ):
        people[wid].append(name)
    subjects: dict[uuid.UUID, list[str]] = defaultdict(list)
    for wid, name in db.execute(
        select(WorkSubject.work_id, WorkSubject.name).where(WorkSubject.work_id.in_(ids))
    ):
        subjects[wid].append(name)
    for wid, codes in _genres(db, ids).items():
        subjects[wid].append(genres.search_text(codes))
    extra: dict[uuid.UUID, list[str]] = defaultdict(list)
    contents: dict[uuid.UUID, list[str]] = defaultdict(list)
    editions: dict[uuid.UUID, list[uuid.UUID]] = defaultdict(list)
    for wid, e in db.execute(
        select(EditionWork.work_id, Edition)
        .join(Edition, Edition.id == EditionWork.edition_id)
        .where(EditionWork.work_id.in_(ids), Edition.deleted_at.is_(None))
    ):
        extra[wid] += [v for v in (e.title, e.subtitle, e.publisher, e.isbn13, e.isbn10) if v]
        if e.toc_text:
            contents[wid].append(e.toc_text)
        editions[e.id].append(wid)
    if editions:
        for eid, name in db.execute(
            select(EditionContributor.edition_id, Creator.name)
            .join(Creator, Creator.id == EditionContributor.creator_id)
            .where(EditionContributor.edition_id.in_(list(editions)))
        ):
            for wid in editions[eid]:
                people[wid].append(name)
    series_ids = {w.series_id for w in works if w.series_id}
    series = (
        dict(db.execute(select(Series.id, Series.name).where(Series.id.in_(series_ids))).all())
        if series_ids
        else {}
    )
    return [
        {
            "work_id": w.id.hex,
            "library_id": w.library_id.hex,
            "title": fold(" ".join(v for v in (w.title, w.subtitle, w.original_title) if v)),
            "people": fold(" ".join(people[w.id])),
            "series": fold(series.get(w.series_id, "") if w.series_id else ""),
            "subjects": fold(" ".join(subjects[w.id])),
            "extra": fold(" ".join(extra[w.id])),
            "contents": fold(" ".join(contents[w.id])),
        }
        for w in works
    ]


def reindex(db: Session, work_ids: Iterable[uuid.UUID]) -> None:
    ids = list(set(work_ids))
    for start in range(0, len(ids), 500):
        chunk = ids[start : start + 500]
        db.execute(_fts.delete().where(_fts.c.work_id.in_(chunk)))
        rows = _rows(db, chunk)
        if rows:
            db.execute(
                text(
                    "INSERT INTO works_fts (work_id, library_id, title, people, series, subjects, "
                    "extra, contents) VALUES (:work_id, :library_id, :title, :people, :series, "
                    ":subjects, :extra, :contents)"
                ),
                rows,
            )


def rebuild(db: Session) -> None:
    """Index every work from scratch (used by the migration that creates the index)."""
    db.execute(_fts.delete())
    reindex(db, db.scalars(select(Work.id)))


# ---------------------------------------------------------------- change tracking

# Called before a commit with the works it changes (e.g. to update their folders).
changed_hooks: list[Callable[[Session, set[uuid.UUID]], None]] = []


def _affected(db: Session, marks: dict[str, set[uuid.UUID]]) -> set[uuid.UUID]:
    works = set(marks["work"])
    if marks["edition"]:
        works.update(
            db.scalars(
                select(EditionWork.work_id).where(EditionWork.edition_id.in_(marks["edition"]))
            )
        )
    if marks["creator"]:
        works.update(
            db.scalars(
                select(WorkContributor.work_id).where(
                    WorkContributor.creator_id.in_(marks["creator"])
                )
            )
        )
        works.update(
            db.scalars(
                select(EditionWork.work_id)
                .join(
                    EditionContributor,
                    EditionContributor.edition_id == EditionWork.edition_id,
                )
                .where(EditionContributor.creator_id.in_(marks["creator"]))
            )
        )
    if marks["series"]:
        works.update(db.scalars(select(Work.id).where(Work.series_id.in_(marks["series"]))))
    return works


def _mark(session: Session, objects: Iterable[Any]) -> None:
    marks: dict[str, set[uuid.UUID]] = session.info.setdefault(
        _INFO_KEY, {"work": set(), "edition": set(), "creator": set(), "series": set()}
    )
    for obj in objects:
        if isinstance(obj, Work):
            marks["work"].add(obj.id)
        elif isinstance(obj, WorkContributor | WorkGenre | WorkSubject):
            marks["work"].add(obj.work_id)
        elif isinstance(obj, Edition):
            marks["edition"].add(obj.id)
        elif isinstance(obj, EditionWork):
            marks["work"].add(obj.work_id)
            marks["edition"].add(obj.edition_id)
        elif isinstance(obj, EditionContributor):
            marks["edition"].add(obj.edition_id)
        elif isinstance(obj, Creator):
            marks["creator"].add(obj.id)
        elif isinstance(obj, Series):
            marks["series"].add(obj.id)


def _after_flush(session: Session, _ctx: Any) -> None:
    _mark(session, [*session.new, *session.dirty, *session.deleted])


def _before_commit(session: Session) -> None:
    # Savepoints (one per row of an import) only collect marks; the outermost
    # commit indexes all touched works at once.
    if session.in_nested_transaction():
        return
    session.flush()
    marks = session.info.pop(_INFO_KEY, None)
    if marks and any(marks.values()):
        works = _affected(session, marks)
        reindex(session, works)
        for hook in changed_hooks:
            hook(session, works)


def _after_rollback(session: Session, previous: SessionTransaction) -> None:
    # A rolled back savepoint keeps the marks: indexing a work that is gone again
    # only removes nothing, while the marks of the rest of the transaction count.
    if not previous.nested:
        session.info.pop(_INFO_KEY, None)


def install() -> None:
    """Keep the index in sync for every ORM session (idempotent)."""
    if not event.contains(Session, "after_flush", _after_flush):
        event.listen(Session, "after_flush", _after_flush)
        event.listen(Session, "before_commit", _before_commit)
        event.listen(Session, "after_soft_rollback", _after_rollback)


def ensure_index(db: Session) -> bool:
    """Rebuild the index when it does not match the works (new or restored database).

    Returns True when it was rebuilt.
    """
    indexed = db.scalar(select(func.count()).select_from(_fts)) or 0
    alive = db.scalar(select(func.count()).select_from(Work).where(Work.deleted_at.is_(None))) or 0
    if indexed == alive:
        return False
    rebuild(db)
    return True
