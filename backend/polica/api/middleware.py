"""HTTP middleware: request id + logging, security headers, origin check."""

import logging
import time
from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

from polica.api.errors import error_body
from polica.config import Settings
from polica.db import uuid7
from polica.logging_setup import request_id_var

log = logging.getLogger("polica.request")

# Svelte transitions set inline styles, hence 'unsafe-inline' for styles only.
# Scripts are strictly same-origin. blob: is needed for camera snapshots and
# previews, and by the reader: a chapter of an ebook is a blob: page in a sandboxed
# frame, with its styles, fonts and images as blobs. Such a page inherits this
# policy, so scripts in a book never run and nothing is loaded from elsewhere.
CSP = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self' 'unsafe-inline' blob:",
        "img-src 'self' data: blob:",
        "media-src 'self' blob:",
        "font-src 'self' data: blob:",
        "connect-src 'self'",
        "worker-src 'self' blob:",
        "frame-src 'self' blob:",
        "frame-ancestors 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "object-src 'none'",
    ]
)

Next = Callable[[Request], Awaitable[Response]]


def _origin(url: str) -> str:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}".lower()


def install(app: FastAPI, settings: Settings) -> None:
    allowed_origin = _origin(settings.public_url)

    @app.middleware("http")
    async def security(request: Request, call_next: Next) -> Response:
        # Reject cross-site state-changing requests (defence in depth next to CSRF tokens).
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("origin")
            if origin and origin.lower() != allowed_origin:
                return JSONResponse(error_body("bad_origin", "origin not allowed"), status_code=403)
        response = await call_next(request)
        h = response.headers
        h.setdefault("Content-Security-Policy", CSP)
        h.setdefault("X-Content-Type-Options", "nosniff")
        h.setdefault("X-Frame-Options", "DENY")
        h.setdefault("Referrer-Policy", "same-origin")
        h.setdefault("Permissions-Policy", "camera=(self), microphone=(), geolocation=()")
        h.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        if settings.cookie_secure:
            h.setdefault("Strict-Transport-Security", "max-age=31536000")
        if request.url.path.startswith("/api/"):
            h.setdefault("Cache-Control", "no-store")
        return response

    @app.middleware("http")
    async def request_log(request: Request, call_next: Next) -> Response:
        rid = str(uuid7())
        token = request_id_var.set(rid)
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["X-Request-ID"] = rid
            return response
        finally:
            route = request.scope.get("route")
            # Route template, never the raw path: raw paths may contain tokens.
            path = getattr(route, "path", None) or "<unmatched>"
            log.info(
                "request",
                extra={
                    "method": request.method,
                    "route": path,
                    "status": status,
                    "ms": round((time.perf_counter() - start) * 1000, 1),
                },
            )
            request_id_var.reset(token)
