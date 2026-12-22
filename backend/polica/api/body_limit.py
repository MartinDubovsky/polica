"""Limits on request bodies, applied before anything reads or parses them.

FastAPI parses JSON and multipart bodies before it checks who is asking, so without
this anyone could fill the memory or the temporary directory. Small bodies are
enough everywhere but on the upload routes, and those need a signed-in user first.
"""

import json
import re
from collections.abc import Callable

from starlette.concurrency import run_in_threadpool
from starlette.requests import cookie_parser
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from polica.api.errors import error_body
from polica.config import Settings
from polica.media import MAX_UPLOAD_BYTES
from polica.services import csv_import, file_imports

MB = 1024 * 1024
ANONYMOUS = 64 * 1024
SIGNED_IN = 4 * MB
OVERHEAD = MB  # multipart boundaries and the other form fields

_LIB = r"/api/v1/libraries/[^/]+"
_UPLOADS: tuple[tuple[re.Pattern[str], Callable[[Settings], int]], ...] = (
    (re.compile(rf"{_LIB}/(media|shelf-photos/upload)"), lambda _: MAX_UPLOAD_BYTES),
    (re.compile(rf"{_LIB}/import/csv(/preview)?"), lambda _: csv_import.MAX_BYTES),
    (re.compile(rf"{_LIB}/file-imports/.+"), lambda _: file_imports.MAX_CHUNK),
    (re.compile(r"/api/v1/libraries/import"), lambda s: s.import_max_mb * MB),
)


class BodyLimit:
    """ASGI middleware. ``signed_in`` tells whether a session token is valid."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        settings: Settings,
        cookie: str,
        signed_in: Callable[[str], bool],
    ) -> None:
        self.app = app
        self.settings = settings
        self.cookie = cookie
        self.signed_in = signed_in

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] in ("GET", "HEAD", "OPTIONS"):
            await self.app(scope, receive, send)
            return
        headers = {k.lower(): v.decode("latin-1") for k, v in scope["headers"]}
        token = cookie_parser(headers.get(b"cookie", "")).get(self.cookie)
        path = scope["path"].rstrip("/")
        limit = SIGNED_IN if token or path == "/mcp" else ANONYMOUS
        upload = next((size for rx, size in _UPLOADS if rx.fullmatch(path)), None)
        if upload is not None:
            if not token or not await run_in_threadpool(self.signed_in, token):
                await _refuse(send, 401, "unauthorized", "login required")
                return
            limit = max(limit, upload(self.settings) + OVERHEAD)

        length = headers.get(b"content-length", "")
        if length.isdigit() and int(length) > limit:
            await _refuse(send, 413, "body_too_large", "the request is too large")
            return

        received = 0
        too_large = started = False

        async def counted() -> Message:
            nonlocal received, too_large
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    too_large = True
                    return {"type": "http.disconnect"}  # the app stops reading
            return message

        async def guarded(message: Message) -> None:
            nonlocal started
            if too_large and not started:
                return  # whatever the app says about the "disconnect"
            started = True
            await send(message)

        try:
            await self.app(scope, counted, guarded)
        except Exception:
            if not too_large or started:
                raise
        if too_large and not started:
            await _refuse(send, 413, "body_too_large", "the request is too large")


async def _refuse(send: Send, status: int, code: str, message: str) -> None:
    body = json.dumps(error_body(code, message)).encode()
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
                (b"x-content-type-options", b"nosniff"),
                (b"cache-control", b"no-store"),
                (b"connection", b"close"),
            ],
        }
    )
    await send({"type": "http.response.body", "body": body})
