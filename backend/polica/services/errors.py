"""Service-layer errors. The API maps them to HTTP responses with stable codes
that the frontend translates (never show raw messages to users)."""

from typing import Any


class ServiceError(Exception):
    status = 400
    code = "error"

    def __init__(self, message: str = "", *, code: str | None = None, **details: Any) -> None:
        super().__init__(message or self.code)
        if code:
            self.code = code
        self.details = details


class NotFound(ServiceError):
    status = 404
    code = "not_found"


class Unauthorized(ServiceError):
    status = 401
    code = "unauthorized"


class Forbidden(ServiceError):
    status = 403
    code = "forbidden"


class Conflict(ServiceError):
    status = 409
    code = "conflict"


class InvalidInput(ServiceError):
    status = 422
    code = "invalid_input"


class RateLimited(ServiceError):
    status = 429
    code = "rate_limited"


class UpstreamError(ServiceError):
    status = 502
    code = "upstream_error"


class Unavailable(ServiceError):
    """A feature that needs something the server does not have (e.g. Tesseract)."""

    status = 503
    code = "unavailable"
