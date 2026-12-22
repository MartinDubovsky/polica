"""Outbound HTTP restricted to allow-listed hosts (protection against SSRF).

Redirects are followed manually so that every hop is checked against the list.
"""

import io
import logging
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx
from PIL import Image

from polica.services.errors import InvalidInput, UpstreamError

log = logging.getLogger(__name__)

ALLOWED_HOSTS: tuple[str, ...] = (
    "www.googleapis.com",
    "books.google.com",
    ".googleusercontent.com",
    "openlibrary.org",
    "covers.openlibrary.org",
    ".archive.org",  # Open Library covers redirect to archive.org storage
    "obalkyknih.cz",
    ".obalkyknih.cz",
    "obalky.cvtisr.sk",  # the Slovak partner of Obálky knih keeps the files of Slovak books
)

MAX_JSON_BYTES = 5 * 1024 * 1024
MAX_TEXT_BYTES = 1024 * 1024
MAX_IMAGE_BYTES = 15 * 1024 * 1024
MAX_REDIRECTS = 3
# Images smaller than this are placeholders ("no cover"), not real covers.
MIN_COVER_SIDE = 20


def host_allowed(url: str) -> bool:
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        return False
    if parts.port not in (None, 443):
        return False
    host = parts.hostname.lower()
    for allowed in ALLOWED_HOSTS:
        if allowed.startswith("."):
            if host.endswith(allowed):
                return True
        elif host == allowed:
            return True
    return False


class SafeHttp:
    def __init__(
        self, *, user_agent: str, timeout: float, transport: httpx.BaseTransport | None = None
    ) -> None:
        self._client = httpx.Client(
            headers={"User-Agent": user_agent},
            timeout=timeout,
            follow_redirects=False,
            transport=transport,
        )

    def close(self) -> None:
        self._client.close()

    def _get(
        self, url: str, max_bytes: int, params: dict[str, Any] | None = None
    ) -> httpx.Response:
        for _ in range(MAX_REDIRECTS + 1):
            if not host_allowed(url):
                log.warning("host not allowed", extra={"host": urlsplit(url).hostname})
                raise InvalidInput("host not allowed", code="host_not_allowed")
            try:
                with self._client.stream("GET", url, params=params) as resp:
                    if resp.is_redirect:
                        location = resp.headers.get("location", "")
                        url = urljoin(str(resp.url), location)
                        params = None
                        continue
                    body = bytearray()
                    for chunk in resp.iter_bytes():
                        body.extend(chunk)
                        if len(body) > max_bytes:
                            raise UpstreamError("response too large")
                    # The body is already decoded: drop the headers that describe the
                    # wire encoding, or httpx would try to decompress it again.
                    headers = [
                        (k, v)
                        for k, v in resp.headers.multi_items()
                        if k.lower() not in ("content-encoding", "content-length")
                    ]
                    return httpx.Response(
                        resp.status_code,
                        headers=headers,
                        content=bytes(body),
                        request=resp.request,
                    )
            except httpx.HTTPError as exc:
                log.warning(
                    "upstream request failed",
                    extra={"host": urlsplit(url).hostname, "error": type(exc).__name__},
                )
                raise UpstreamError("upstream request failed") from exc
        raise UpstreamError("too many redirects")

    def get_json(self, url: str, params: dict[str, Any] | None = None) -> Any:
        resp = self._get(url, MAX_JSON_BYTES, params)
        if resp.status_code == 404:
            return None
        if resp.status_code >= 400:
            raise UpstreamError("upstream error", status=resp.status_code)
        try:
            return resp.json()
        except ValueError as exc:
            raise UpstreamError("invalid upstream response") from exc

    def get_text(self, url: str) -> str | None:
        resp = self._get(url, MAX_TEXT_BYTES)
        if resp.status_code == 404:
            return None
        if resp.status_code >= 400:
            raise UpstreamError("upstream error", status=resp.status_code)
        if not resp.headers.get("content-type", "").startswith("text/plain"):
            return None
        return resp.text

    def get_image(self, url: str) -> bytes | None:
        resp = self._get(url, MAX_IMAGE_BYTES)
        if resp.status_code == 404:
            return None
        if resp.status_code >= 400:
            raise UpstreamError("upstream error", status=resp.status_code)
        if not resp.headers.get("content-type", "").startswith("image/"):
            return None
        if _is_placeholder(resp.content):
            return None
        return resp.content


def _is_placeholder(data: bytes) -> bool:
    try:
        with Image.open(io.BytesIO(data)) as img:
            return min(img.size) < MIN_COVER_SIDE
    except OSError, ValueError, Image.DecompressionBombError:
        return False  # not decodable here; the image store validates it properly
