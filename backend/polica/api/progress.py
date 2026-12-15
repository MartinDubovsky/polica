"""Long imports with progress, streamed as server-sent events.

A big CSV or library import can take minutes, longer than a reverse proxy
waits for the first byte (Cloudflare: 100 s). When the client asks for
``Accept: text/event-stream``, the work runs in its own thread with its own
database session, and the response streams ``progress`` events (``{"done",
"total"}``) and ends with one ``result`` event (the normal JSON body) or one
``error`` event (the normal error body). Input is checked before the stream
starts, so bad requests still get a plain 4xx. If the client goes away, the
work stops at the next row and nothing is saved.
"""

import json
import logging
import queue
import threading
import time
from collections.abc import Callable, Iterator
from typing import Any

from fastapi import Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from polica.api.deps import AppState, Auth
from polica.api.errors import error_body
from polica.services.context import Actor, Ctx, Source
from polica.services.errors import ServiceError

log = logging.getLogger(__name__)

Progress = Callable[[int, int], None]
"""Called with (done, total) as the work goes on."""

# OpenAPI: these endpoints answer with progress events when asked for.
STREAMED: dict[int | str, dict[str, Any]] = {
    200: {"content": {"text/event-stream": {}}, "description": "With Accept: text/event-stream"}
}

INTERVAL = 0.4  # seconds between progress events at most
KEEP_ALIVE = 10.0  # a comment line while nothing else is sent


class Cancelled(Exception):
    """The client went away."""


def wants_stream(request: Request) -> bool:
    return "text/event-stream" in request.headers.get("accept", "")


def _event(kind: str, data: Any) -> bytes:
    return f"event: {kind}\ndata: {json.dumps(jsonable_encoder(data))}\n\n".encode()


def stream(
    state: AppState, auth: Auth, work: Callable[[Ctx, Progress], BaseModel], *, source: Source
) -> StreamingResponse:
    """Run ``work`` (which must not commit) and stream its progress and result."""
    events: queue.Queue[bytes | None] = queue.Queue()
    cancel = threading.Event()
    actor = Actor(
        user_id=auth.user.id, source=source, is_instance_admin=auth.user.is_instance_admin
    )
    last = 0.0

    def report(done: int, total: int) -> None:
        nonlocal last
        if cancel.is_set():
            raise Cancelled
        now = time.monotonic()
        if now - last >= INTERVAL or done >= total:
            last = now
            events.put(_event("progress", {"done": done, "total": total}))

    def run() -> None:
        with state.database.session_factory() as db:
            try:
                result = work(Ctx(db=db, actor=actor), report)
                db.commit()
                events.put(_event("result", result))
            except Cancelled:
                db.rollback()
            except ServiceError as e:
                db.rollback()
                events.put(_event("error", error_body(e.code, str(e), e.details)))
            except Exception:
                db.rollback()
                log.exception("long operation failed")
                events.put(_event("error", error_body("internal_error", "internal error")))
            finally:
                events.put(None)

    def body() -> Iterator[bytes]:
        thread = threading.Thread(target=run, name="polica-import", daemon=True)
        thread.start()
        try:
            while True:
                try:
                    item = events.get(timeout=KEEP_ALIVE)
                except queue.Empty:
                    yield b": keep-alive\n\n"
                    continue
                if item is None:
                    return
                yield item
        finally:
            cancel.set()

    return StreamingResponse(
        body(),
        media_type="text/event-stream",
        # no buffering on the way (nginx, some proxies); the data must not be cached
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
