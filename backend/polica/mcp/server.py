"""MCP tools and prompts.

Every tool runs as the user who connected the client, in the library they chose,
through the same service layer as the web UI. Tools that change library content
only create proposals that a library manager approves in Polica.
"""

import json
import uuid
from collections.abc import Callable
from datetime import date
from typing import Annotated, Any, Literal, TypeVar

import anyio
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.mcpserver.utilities.types import Image
from mcp_types import ImageContent, TextContent, ToolAnnotations
from pydantic import Field
from sqlalchemy import select

from polica.api import browse as browse_api
from polica.api import stats as stats_api
from polica.api.deps import AppState
from polica.api.proposals import set_detail
from polica.models import Edition, Item, Shelf, ShelfPhoto, Work
from polica.security.ratelimit import SlidingWindowLimiter
from polica.services import (
    browse,
    catalog,
    entities,
    filters,
    libraries,
    notes,
    organize,
    photos,
    reading,
    stats,
)
from polica.services import proposals as proposal_svc
from polica.services.context import Actor, Ctx, Role
from polica.services.errors import RateLimited, ServiceError
from polica.services.oauth import SCOPE_PROPOSE, SCOPE_READ
from polica.version import get_version

T = TypeVar("T")

READ = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
PROPOSE = ToolAnnotations(
    readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False
)

INSTRUCTIONS = """\
Polica is a home library: works (the abstract text) have editions (ISBN, format,
publisher); a copy (item) is a physical book or a file and may stand on a shelf
(room > bookcase > shelf). Readings record who read which work and when; loans track
copies lent out or borrowed. Notes, quotes and highlights belong to a work
(list_notes); you can propose new ones, e.g. a transcript of a page the user sends.
get_statistics summarises the library and who read how much.

You act on behalf of the user who connected you, in one library. Reading tools return
data directly. You never change the library yourself: propose_changes stores proposals
that a library manager reviews and approves or rejects in Polica. Tell the user that
changes wait for approval and give them the link from the tool result.

Before proposing, search first to avoid duplicates, and call describe_data_model to
see the exact fields. Put related changes in one change set; refer to a record you
propose in the same set by giving its create change a "ref" and using "$ref:<ref>"
wherever its id is needed. Give a short reason and your confidence with every change.

Shelf photos: users queue photos of their bookcases for you (list_shelf_photos). Read
each with get_shelf_photo (shelf by shelf when the shelves are marked), compare the
spines with the copies already on the shelves, and propose new copies, moves and the
order on the shelf (shelf_position from 0, left to right) with a spine_box for each.
Then mark the photo with set_shelf_photo_status, linking the change set.
Answer the user in their language.
"""


def _uuid(value: str, what: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError:
        raise ToolError(f"invalid {what}") from None


def _record(spec: entities.EntitySpec, ctx: Ctx, obj: Any) -> dict[str, Any]:
    data = entities.jsonable(spec.snapshot(ctx, obj))
    data.update(id=str(obj.id), version=obj.version)
    return data  # type: ignore[no-any-return]


def build_server(state: AppState) -> MCPServer:
    database, settings = state.database, state.settings
    server: MCPServer = MCPServer(
        name="polica",
        title="Polica",
        description="Home library: books, shelves, readings and loans",
        instructions=INSTRUCTIONS,
        version=get_version(),
    )
    limiter = SlidingWindowLimiter(settings.mcp_requests_per_minute, 60)

    async def run(scope: str, fn: Callable[[Ctx, uuid.UUID], T]) -> T:
        token = get_access_token()
        if token is None or not token.subject or not token.claims:
            raise ToolError("not authorized")
        if scope not in token.scopes:
            raise ToolError(
                "this connection may only read the library; reconnect and allow proposals"
            )
        grant = str(token.claims["grant_id"])
        if limiter.is_blocked(grant):
            raise ToolError(RateLimited.code)
        limiter.hit(grant)
        user_id = uuid.UUID(token.subject)
        library_id = uuid.UUID(str(token.claims["library_id"]))

        def work() -> T:
            with database.session_factory() as db:
                ctx = Ctx(db=db, actor=Actor(user_id=user_id, source="mcp"))
                try:
                    result = fn(ctx, library_id)
                    db.commit()
                    return result
                except BaseException:
                    db.rollback()
                    raise

        try:
            return await anyio.to_thread.run_sync(work)
        except ServiceError as exc:
            detail = {"error": exc.code, "message": str(exc), **entities.jsonable(exc.details)}
            raise ToolError(json.dumps(detail, ensure_ascii=False)) from exc

    def link(library_id: uuid.UUID, path: str = "") -> str:
        return f"{settings.public_url}/l/{library_id}{path}"

    # ------------------------------------------------------------ reading tools

    @server.tool(annotations=READ)
    async def search_library(
        query: Annotated[str, Field(max_length=300)] = "",
        filter: Annotated[
            dict[str, Any] | None,
            Field(
                description=(
                    'Optional filter tree: {"op": "and"|"or", "items": [condition or group]}; '
                    'condition = {"field": name, "values": [...], "negate": false}. Fields: '
                    "q (text), format (print_book, ebook, audiobook, magazine, comic, "
                    "other_print), audience, language, creator (id), series (id), "
                    "genre (code, see describe_data_model of a work; no values = has any), "
                    "subject (free-text topic), "
                    "room/bookcase/shelf (id), unplaced, list (id), year and added "
                    "(range: values [from, to]), ownership, condition, signed, first_edition, "
                    "has_cover, has_copy, wish (read|buy), read_status, reader, read_by, "
                    "reading_by (person ids), rating (range)."
                )
            ),
        ] = None,
        sort: Literal["title", "added", "year", "author"] = "title",
        descending: bool = False,
        limit: Annotated[int, Field(ge=1, le=100)] = 25,
        offset: Annotated[int, Field(ge=0)] = 0,
    ) -> dict[str, Any]:
        """Find works (books) in the library by text and/or a filter. Text search ignores
        case and diacritics and matches title, authors, series and ISBN."""

        def do(ctx: Ctx, lib: uuid.UUID) -> dict[str, Any]:
            items: list[Any] = []
            if query.strip():
                items.append({"field": "q", "values": [query]})
            if filter:
                items.append(filter)
            group = filters.parse({"op": "and", "items": items}) if items else None
            total, cards = browse.browse(
                ctx, lib, group, sort=sort, descending=descending, limit=limit, offset=offset
            )
            return {
                "total": total,
                "offset": offset,
                "works": [
                    browse_api.WorkCard.model_validate(c, from_attributes=True).model_dump(
                        mode="json"
                    )
                    for c in cards
                ],
            }

        return await run(SCOPE_READ, do)

    @server.tool(annotations=READ)
    async def get_work(work_id: str) -> dict[str, Any]:
        """Everything about one work: editions, copies with their shelves, creators,
        series, lists, readings, loans and notes (quotes, highlights)."""
        wid = _uuid(work_id, "work_id")

        def do(ctx: Ctx, lib: uuid.UUID) -> dict[str, Any]:
            detail = browse_api.work_detail(lib, wid, ctx)
            return detail.model_dump(mode="json")  # type: ignore[no-any-return]

        return await run(SCOPE_READ, do)

    @server.tool(annotations=READ)
    async def get_item(item_id: str) -> dict[str, Any]:
        """One copy (item) with its edition, work, shelf location and loans."""
        iid = _uuid(item_id, "item_id")

        def do(ctx: Ctx, lib: uuid.UUID) -> dict[str, Any]:
            item: Item = entities.load(ctx, catalog.ITEM, lib, iid)
            edition = ctx.db.get(Edition, item.edition_id)
            work_ids = [ew.work_id for ew in edition.works] if edition else []
            works = [w for w in (ctx.db.get(Work, i) for i in work_ids) if w is not None]
            paths = browse.shelf_paths(ctx, lib, {item.shelf_id} if item.shelf_id else set())
            return {
                "item": _record(catalog.ITEM, ctx, item),
                "edition": _record(catalog.EDITION, ctx, edition) if edition else None,
                "works": [{"id": str(w.id), "title": w.title} for w in works],
                "shelf": {k: str(v) for k, v in vars(paths[0]).items()} if paths else None,
                "loans": [
                    _record(reading.LOAN, ctx, row.loan)
                    for row in reading.loans(ctx, lib, state="all", item_ids=[item.id])
                ],
            }

        return await run(SCOPE_READ, do)

    @server.tool(annotations=READ)
    async def list_locations() -> dict[str, Any]:
        """Rooms, their bookcases and shelves (in order) with the number of copies on
        each shelf, and the number of copies without a place."""

        def do(ctx: Ctx, lib: uuid.UUID) -> dict[str, Any]:
            tree = browse_api.locations(lib, ctx)
            return tree.model_dump(mode="json")  # type: ignore[no-any-return]

        return await run(SCOPE_READ, do)

    @server.tool(annotations=READ)
    async def get_shelf(shelf_id: str) -> dict[str, Any]:
        """The copies on one shelf in their order (left to right), with titles, authors
        and where their spines are on a shelf photo (spine_box), if known."""
        sid = _uuid(shelf_id, "shelf_id")

        def do(ctx: Ctx, lib: uuid.UUID) -> dict[str, Any]:
            shelf: Shelf = entities.load(ctx, catalog.SHELF, lib, sid)
            paths = browse.shelf_paths(ctx, lib, {shelf.id})
            items = photos.shelf_items(ctx, lib, [shelf.id]).get(shelf.id, [])
            return {
                "shelf": {k: str(v) for k, v in vars(paths[0]).items()} if paths else None,
                "items": [entities.jsonable(vars(i)) for i in items],
            }

        return await run(SCOPE_READ, do)

    # ------------------------------------------------------------ shelf photos

    @server.tool(annotations=READ)
    async def list_shelf_photos(
        status: Literal["queued", "done", "problem", "none", "all"] = "queued",
    ) -> dict[str, Any]:
        """Photos of bookcases or shelves. "queued" ones wait for you: read each with
        get_shelf_photo, propose what you see, then call set_shelf_photo_status."""

        def do(ctx: Ctx, lib: uuid.UUID) -> dict[str, Any]:
            rows = photos.list_photos(ctx, lib, None if status == "all" else status)
            return {
                "photos": [
                    {
                        "photo_id": str(r.photo.id),
                        "status": r.photo.status,
                        "status_note": r.photo.status_note,
                        "uploaded_at": r.photo.created_at.isoformat(),
                        "room": r.room,
                        "bookcase_id": str(r.photo.bookcase_id),
                        "bookcase": r.bookcase,
                        "shelf_id": str(r.photo.shelf_id) if r.photo.shelf_id else None,
                        "shelf": r.shelf,
                        "shelves_marked": [
                            {"shelf_id": str(i), "name": n}
                            for i, n in r.shelves
                            if str(i) in (r.photo.shelf_bounds or {})
                        ],
                        "note": r.photo.note,
                    }
                    for r in rows
                ]
            }

        return await run(SCOPE_READ, do)

    @server.tool(annotations=READ)
    async def get_shelf_photo(
        photo_id: str,
        shelf_id: Annotated[
            str | None,
            Field(
                description=(
                    "Return only this shelf's strip of the photo, in more detail (only for "
                    "shelves listed in shelves_marked)"
                )
            ),
        ] = None,
    ) -> list[TextContent | ImageContent]:
        """A shelf photo as an image, with the bookcase's shelves and the copies on them
        in order. Read the spines left to right. Give each copy you propose a spine_box
        {"photo_id", "x", "y", "w", "h"}: fractions (0-1) of the image you received,
        x/y = top-left corner. If you asked for one shelf's strip, also put that
        shelf_id into the spine_box; Polica converts it to the whole photo."""
        pid = _uuid(photo_id, "photo_id")
        sid = _uuid(shelf_id, "shelf_id") if shelf_id else None

        def do(ctx: Ctx, lib: uuid.UUID) -> tuple[dict[str, Any], bytes]:
            image, part = photos.photo_image(ctx, settings, lib, pid, sid)
            photo: ShelfPhoto = entities.load(ctx, photos.SHELF_PHOTO, lib, pid)
            view = photos.bookcase_view(ctx, lib, photo.bookcase_id)
            shelves = [s for s in view.shelves if sid is None or s.id == sid]
            info = {
                "photo_id": str(photo.id),
                "status": photo.status,
                "room": view.room,
                "bookcase_id": str(view.id),
                "bookcase": view.name,
                "photo_of_shelf_id": str(photo.shelf_id) if photo.shelf_id else None,
                "image_shows": "one shelf strip" if sid else "the whole photo",
                "strip_of_photo": {"top": part[0], "bottom": part[1]} if sid else None,
                "shelves": [
                    {
                        "shelf_id": str(s.id),
                        "name": s.name,
                        "position_from_top": s.position,
                        "strip_on_photo": (photo.shelf_bounds or {}).get(str(s.id)),
                        "copies_in_order": [
                            {
                                "item_id": str(i.item_id),
                                "version": i.version,
                                "work_id": str(i.work_id) if i.work_id else None,
                                "title": i.title,
                                "authors": i.authors,
                                "format": i.format,
                                "isbn13": i.isbn13,
                                "shelf_position": i.shelf_position,
                                "spine_box": i.spine_box,
                            }
                            for i in s.items
                        ],
                    }
                    for s in shelves
                ],
            }
            return info, image

        info, image = await run(SCOPE_READ, do)
        return [
            TextContent(type="text", text=json.dumps(info, ensure_ascii=False)),
            Image(data=image, format="jpeg").to_image_content(),
        ]

    @server.tool(annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False))
    async def set_shelf_photo_status(
        photo_id: str,
        status: Annotated[
            Literal["done", "problem", "queued"],
            Field(description='"done" when processed, "problem" when it cannot be read'),
        ],
        note: Annotated[
            str | None,
            Field(max_length=2000, description="Why it is a problem, or a short summary"),
        ] = None,
        change_set_id: Annotated[
            str | None, Field(description="The change set with the proposals from this photo")
        ] = None,
    ) -> dict[str, Any]:
        """Mark a queued photo as processed or as a problem (e.g. blurry). This is the
        only thing you change directly; it does not change the library's books."""
        pid = _uuid(photo_id, "photo_id")
        cs = _uuid(change_set_id, "change_set_id") if change_set_id else None

        def do(ctx: Ctx, lib: uuid.UUID) -> dict[str, Any]:
            photo = photos.set_status(ctx, lib, pid, status, note, cs)
            return {"photo_id": str(photo.id), "status": photo.status}

        return await run(SCOPE_PROPOSE, do)

    @server.tool(annotations=READ)
    async def list_people() -> dict[str, Any]:
        """Household members and contacts (people that readings, loans and wishes
        refer to)."""

        def do(ctx: Ctx, lib: uuid.UUID) -> dict[str, Any]:
            rows = entities.list_page(ctx, libraries.PERSON, lib, limit=500)
            return {"people": [_record(libraries.PERSON, ctx, p) for p in rows]}

        return await run(SCOPE_READ, do)

    @server.tool(annotations=READ)
    async def list_lists() -> dict[str, Any]:
        """Lists of works (shared ones and the user's personal ones)."""

        def do(ctx: Ctx, lib: uuid.UUID) -> dict[str, Any]:
            rows = entities.list_page(ctx, organize.LIST, lib, limit=500)
            return {"lists": [_record(organize.LIST, ctx, x) for x in rows]}

        return await run(SCOPE_READ, do)

    @server.tool(annotations=READ)
    async def list_series() -> dict[str, Any]:
        """All series in the library."""

        def do(ctx: Ctx, lib: uuid.UUID) -> dict[str, Any]:
            rows = entities.list_page(ctx, catalog.SERIES, lib, limit=500)
            return {"series": [_record(catalog.SERIES, ctx, x) for x in rows]}

        return await run(SCOPE_READ, do)

    @server.tool(annotations=READ)
    async def find_creator(
        name: Annotated[str, Field(min_length=1, max_length=300)],
    ) -> dict[str, Any]:
        """Find an author or other creator by name (case and diacritics ignored)."""

        def do(ctx: Ctx, lib: uuid.UUID) -> dict[str, Any]:
            ctx.require(lib, Role.viewer)
            creator = catalog.find_creator_by_name(ctx, lib, name)
            return {"creator": _record(catalog.CREATOR, ctx, creator) if creator else None}

        return await run(SCOPE_READ, do)

    @server.tool(annotations=READ)
    async def list_readings(
        start: date | None = None,
        end: date | None = None,
        person_id: str | None = None,
        work_id: str | None = None,
        status: Literal["reading", "finished", "abandoned"] | None = None,
        limit: Annotated[int, Field(ge=1, le=1000)] = 200,
    ) -> dict[str, Any]:
        """Readings that overlap the period [start, end] (an open reading lasts until
        today), newest first, with the work title."""
        pid = _uuid(person_id, "person_id") if person_id else None
        wid = _uuid(work_id, "work_id") if work_id else None

        def do(ctx: Ctx, lib: uuid.UUID) -> dict[str, Any]:
            rows = reading.readings(
                ctx,
                lib,
                start=start,
                end=end,
                person_ids=[pid] if pid else None,
                work_id=wid,
                status=[status] if status else None,
                limit=limit,
            )
            titles = {
                w.id: w.title
                for w in ctx.db.scalars(select(Work).where(Work.id.in_({r.work_id for r in rows})))
            }
            return {
                "readings": [
                    {**_record(reading.READING, ctx, r), "work_title": titles.get(r.work_id)}
                    for r in rows
                ]
            }

        return await run(SCOPE_READ, do)

    @server.tool(annotations=READ)
    async def list_notes(
        query: str | None = None,
        work_id: str | None = None,
        kind: Literal["note", "quote", "highlight"] | None = None,
        tag: str | None = None,
        limit: Annotated[int, Field(ge=1, le=500)] = 100,
    ) -> dict[str, Any]:
        """Notes, quotes and highlights (newest first) with the work title. ``query``
        searches their text, page and tags (case and diacritics do not matter)."""
        wid = _uuid(work_id, "work_id") if work_id else None

        def do(ctx: Ctx, lib: uuid.UUID) -> dict[str, Any]:
            page = notes.list_notes(
                ctx,
                lib,
                work_id=wid,
                kinds=[kind] if kind else None,
                tag=tag,
                q=query,
                limit=limit,
            )
            titles = {
                w.id: w.title
                for w in ctx.db.scalars(
                    select(Work).where(Work.id.in_({n.work_id for n in page.notes}))
                )
            }
            return {
                "total": page.total,
                "notes": [
                    {**_record(notes.NOTE, ctx, n), "work_title": titles.get(n.work_id)}
                    for n in page.notes
                ],
            }

        return await run(SCOPE_READ, do)

    @server.tool(annotations=READ)
    async def get_statistics(
        year: Annotated[int | None, Field(ge=1000, le=3000)] = None,
        person_id: str | None = None,
        query: Annotated[str, Field(max_length=300)] = "",
        filter: Annotated[
            dict[str, Any] | None,
            Field(description="Optional filter tree, the same as in search_library."),
        ] = None,
    ) -> dict[str, Any]:
        """Summary statistics. ``library``: counts of works, editions and copies, by
        format, language, audience, genre, author, room and decade, copies added per
        month and loans. ``reading``: finished readings per year, and for ``year`` (or
        all years) per person: finished, abandoned, reading now, pages, average rating,
        books per month; top authors and genres read. Restrict both to works matching
        ``query``/``filter`` and the readings to one person with ``person_id``."""
        pid = _uuid(person_id, "person_id") if person_id else None

        def do(ctx: Ctx, lib: uuid.UUID) -> dict[str, Any]:
            items: list[Any] = []
            if query.strip():
                items.append({"field": "q", "values": [query]})
            if filter:
                items.append(filter)
            group = filters.parse({"op": "and", "items": items}) if items else None
            lib_stats = stats.library(ctx, lib, group)
            read_stats = stats.readers(
                ctx, lib, year=year, person_ids=[pid] if pid else None, group=group
            )
            return {
                "library": stats_api.LibraryStats.model_validate(lib_stats).model_dump(mode="json"),
                "reading": stats_api.ReadingStats.model_validate(read_stats).model_dump(
                    mode="json"
                ),
            }

        return await run(SCOPE_READ, do)

    @server.tool(annotations=READ)
    async def list_loans(
        state: Literal["active", "overdue", "returned", "all"] = "active",
        direction: Literal["out", "in"] | None = None,
    ) -> dict[str, Any]:
        """Loans of copies: lent out ("out") or borrowed ("in")."""

        def do(ctx: Ctx, lib: uuid.UUID) -> dict[str, Any]:
            rows = reading.loans(ctx, lib, state=state, direction=direction)
            return {
                "loans": [
                    {
                        **_record(reading.LOAN, ctx, r.loan),
                        "work_id": str(r.work.id),
                        "work_title": r.work.title,
                    }
                    for r in rows
                ]
            }

        return await run(SCOPE_READ, do)

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=True))
    async def lookup_book_metadata(
        isbn: Annotated[str, Field(max_length=20)] | None = None,
        query: Annotated[str, Field(max_length=300)] | None = None,
    ) -> dict[str, Any]:
        """Look a book up in external catalogues (Google Books, Open Library, Obálky
        knih) by ISBN or by title/author. Nothing is saved."""
        if not isbn and not query:
            raise ToolError("give isbn or query")
        meta = state.metadata

        def do(ctx: Ctx, lib: uuid.UUID) -> dict[str, Any]:
            ctx.require(lib, Role.editor)
            if isbn:
                found = meta.by_isbn(isbn)
                return {"results": [found.model_dump(mode="json")] if found else []}
            return {"results": [r.model_dump(mode="json") for r in meta.search(query or "", 10)]}

        return await run(SCOPE_PROPOSE, do)

    # ------------------------------------------------------------ proposals

    @server.tool(annotations=READ)
    async def describe_data_model(
        entity: Literal[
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
        ],
    ) -> dict[str, Any]:
        """JSON schemas of the data for proposing a new record ("create") or a change
        ("update": send only the fields that change), and which fields refer to other
        records."""
        spec = entities.get_spec(entity)
        refs = {k: v.entity for k, v in spec.references.items()}
        return {
            "entity": entity,
            "create": spec.create_schema.model_json_schema(),
            "update": spec.update_schema.model_json_schema(),
            "references": refs,
            "move": sorted(proposal_svc.MOVE_FIELDS) if entity == "item" else None,
        }

    @server.tool(annotations=PROPOSE)
    async def propose_changes(
        changes: Annotated[
            list[proposal_svc.ChangeIn],
            Field(min_length=1, max_length=proposal_svc.MAX_PER_CALL),
        ],
        title: Annotated[str, Field(max_length=200)] | None = None,
        summary: Annotated[str, Field(max_length=5000)] | None = None,
        change_set_id: str | None = None,
        idempotency_key: Annotated[str, Field(max_length=100)] | None = None,
    ) -> dict[str, Any]:
        """Propose changes to the library. NOTHING CHANGES until a library manager
        approves them in Polica.

        Each change: op = create | update | delete | move; entity (see
        describe_data_model); id and version of the record (update, delete, move);
        data (create: all required fields; update: only changed fields; move: shelf_id
        and/or shelf_position of an item); optional ref (name of a new record that later
        changes refer to as "$ref:<name>"); reason, confidence (0-1) and evidence (e.g.
        "photo of shelf 3", "user said").

        Start a new change set with a title, or add to your open one with
        change_set_id (max 100 changes per call, 1000 per set). Send the same
        idempotency_key when retrying a call so nothing is stored twice. Every change is
        validated as if applied; the result lists possible duplicates."""
        set_id = _uuid(change_set_id, "change_set_id") if change_set_id else None
        token = get_access_token()
        client_name = str((token.claims or {}).get("client_name") or "") if token else ""

        def do(ctx: Ctx, lib: uuid.UUID) -> dict[str, Any]:
            result = proposal_svc.propose(
                ctx,
                lib,
                changes,
                change_set_id=set_id,
                title=title,
                summary=summary,
                client_name=client_name or None,
                call_key=idempotency_key,
            )
            cs = result.change_set
            return {
                "status": "waiting_for_approval",
                "message": (
                    "Created as proposals only. Nothing in the library has changed yet; "
                    "a library manager reviews them in Polica."
                ),
                "change_set_id": str(cs.id),
                "url": link(lib, f"/proposals/{cs.id}"),
                "repeated_call": result.repeated,
                "changes": [
                    {
                        "change_id": str(c.id),
                        "op": c.op,
                        "entity": c.entity_type,
                        "ref": c.ref,
                        "warnings": c.warnings or [],
                    }
                    for c in result.changes
                ],
            }

        return await run(SCOPE_PROPOSE, do)

    @server.tool(annotations=PROPOSE)
    async def withdraw_changes(
        change_ids: Annotated[list[str], Field(min_length=1, max_length=1000)],
    ) -> dict[str, Any]:
        """Withdraw your own proposals that were not decided yet."""
        ids = [_uuid(x, "change id") for x in change_ids]

        def do(ctx: Ctx, lib: uuid.UUID) -> dict[str, Any]:
            rows = proposal_svc.withdraw(ctx, lib, ids)
            return {"withdrawn": [str(r.id) for r in rows]}

        return await run(SCOPE_PROPOSE, do)

    @server.tool(annotations=READ)
    async def list_change_sets(
        status: Literal["open", "pending", "partial", "done"] | None = "open",
    ) -> dict[str, Any]:
        """Change sets (proposals) with counts by state: pending, approved, modified,
        rejected, conflict, withdrawn, expired."""

        def do(ctx: Ctx, lib: uuid.UUID) -> dict[str, Any]:
            sets = proposal_svc.list_sets(
                ctx, lib, status=status, expire_days=settings.proposal_expire_days
            )
            return {
                "change_sets": [
                    {
                        "id": str(cs.id),
                        "title": cs.title,
                        "status": cs.status,
                        "created_at": cs.created_at.isoformat(),
                        "counts": proposal_svc.counts(cs),
                        "url": link(lib, f"/proposals/{cs.id}"),
                    }
                    for cs in sets
                ]
            }

        return await run(SCOPE_READ, do)

    @server.tool(annotations=READ)
    async def get_change_set(change_set_id: str) -> dict[str, Any]:
        """One change set with each change, its state, the manager's comment and the
        current state of the record."""
        sid = _uuid(change_set_id, "change_set_id")

        def do(ctx: Ctx, lib: uuid.UUID) -> dict[str, Any]:
            cs = proposal_svc.get_set(ctx, lib, sid)
            return set_detail(ctx, lib, cs).model_dump(mode="json")

        return await run(SCOPE_READ, do)

    # ------------------------------------------------------------ prompts

    @server.prompt(title="Check duplicates")
    def check_duplicates() -> str:
        """Find books that are probably in the library twice and propose merging."""
        return (
            "Look for works in my Polica library that are probably duplicates (same title "
            "and author, or the same ISBN in two works). Use search_library and get_work. "
            "List what you found and why. For clear cases propose changes in one change "
            "set: move editions or copies to the work that stays and delete the empty "
            "duplicate. Do not propose anything you are unsure about; ask me instead."
        )

    @server.prompt(title="Fill in missing data")
    def fill_missing_data() -> str:
        """Complete missing details of books (ISBN, year, publisher, language, genre)."""
        return (
            "Find works in my Polica library with missing details (year, language, genre, "
            "or editions without ISBN, publisher or page count). Use lookup_book_metadata "
            "to find the data, and only when you are confident propose updates in one "
            "change set, with the source as evidence. Summarise what you proposed."
        )

    @server.prompt(title="Assign genres")
    def assign_genres() -> str:
        """Propose genres for books that have none."""
        return (
            "Give genres to the books in my Polica library that have none. Find them with "
            'search_library and the filter {"field": "genre", "values": [], "negate": true}. '
            "The allowed genre codes are in describe_data_model of a work. Decide by the "
            "title, author, description and what you know about the book, use one to three "
            "genres each, and propose them in change sets of at most 100 books. Leave out "
            "books you do not know and list them for me at the end."
        )

    @server.prompt(title="Process new shelf photos")
    def process_shelf_photos() -> str:
        """Go through queued shelf photos and propose the books on them."""
        return (
            "Process the shelf photos waiting in my Polica library. Call "
            "list_shelf_photos, then for each photo get_shelf_photo (for every marked "
            "shelf separately when there are any). Read the book spines left to right. "
            "For each book find out if we already have it (search_library, get_shelf); "
            "if not, find its data with lookup_book_metadata. Propose in one change set "
            "per photo: new books with a copy on the right shelf, moves of copies that "
            "stand elsewhere, and shelf_position in the order on the photo, always with "
            "a spine_box. Only propose what you can read; list unreadable spines in the "
            "change set summary. Finally mark the photo done (or problem, with the "
            "reason) with set_shelf_photo_status and give me the links."
        )

    return server
