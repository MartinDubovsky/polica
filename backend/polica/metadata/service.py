"""Look up books in all enabled providers and merge the results."""

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from polica import isbn as isbnlib
from polica.config import Settings
from polica.metadata.http import SafeHttp
from polica.metadata.model import BookMetadata
from polica.metadata.providers import GoogleBooks, ObalkyKnih, OpenLibrary, Provider
from polica.services.errors import InvalidInput, ServiceError
from polica.text import fold
from polica.version import get_version

log = logging.getLogger(__name__)

# Field priority: first provider with a value wins.
FIELD_PRIORITY: dict[str, tuple[str, ...]] = {
    "title": ("google_books", "open_library"),
    "subtitle": ("google_books", "open_library"),
    "authors": ("google_books", "open_library"),
    "publisher": ("google_books", "open_library"),
    "published_year": ("google_books", "open_library"),
    "language": ("google_books", "open_library"),
    "page_count": ("google_books", "open_library"),
    "description": ("google_books", "open_library"),
    "subjects": ("google_books", "open_library"),
}
# Covers: Obálky knih has the best scans for CZ/SK books, then Open Library, then Google.
COVER_PRIORITY = ("obalky_knih", "open_library", "google_books")
# Title search: how many results with an ISBN get a cover from Obálky knih, and in how
# many parallel requests.
OBALKY_SEARCH_COVERS = 10
OBALKY_WORKERS = 5


class MetadataService:
    def __init__(self, settings: Settings, http: SafeHttp | None = None) -> None:
        contact = f"; {settings.metadata_contact}" if settings.metadata_contact else ""
        self.http = http or SafeHttp(
            user_agent=f"Polica/{get_version()} (home library manager{contact})",
            timeout=settings.http_timeout_seconds,
        )
        self.providers: list[Provider] = []
        if settings.google_books_enabled:
            self.providers.append(GoogleBooks(self.http, settings.google_books_api_key))
        if settings.open_library_enabled:
            self.providers.append(OpenLibrary(self.http))
        if settings.obalky_knih_enabled:
            self.providers.append(ObalkyKnih(self.http))

    def by_isbn(self, raw_isbn: str) -> BookMetadata | None:
        norm = isbnlib.normalize(raw_isbn)
        if norm is None:
            raise InvalidInput("invalid ISBN", field="isbn", code="invalid_isbn")
        isbn13, isbn10 = norm
        results = self._run(lambda p: p.by_isbn(isbn13))
        found = [r for r in results if r is not None]
        if not found:
            return None
        merged = merge(found)
        merged.isbn13, merged.isbn10 = isbn13, isbn10
        return merged

    def search(self, query: str, limit: int = 20) -> list[BookMetadata]:
        query = query.strip()
        if len(query) < 2 or len(query) > 300:
            raise InvalidInput("invalid query", field="q")
        norm = isbnlib.normalize(query)
        if norm:
            hit = self.by_isbn(query)
            return [hit] if hit else []
        lists = self._run(lambda p: p.search(query, limit))
        out: list[BookMetadata] = []
        seen: set[str] = set()
        for result in lists:
            for item in result or []:
                key = item.isbn13 or fold(f"{item.title}|{','.join(item.authors)}")
                if key in seen:
                    continue
                seen.add(key)
                out.append(item)
        out = out[: limit * 2]
        self._add_obalky_covers(out)
        return out

    def _add_obalky_covers(self, results: list[BookMetadata]) -> None:
        """Obálky knih cannot search by title: ask for the covers of results with an ISBN."""
        obalky = next((p for p in self.providers if isinstance(p, ObalkyKnih)), None)
        todo = [r for r in results if r.isbn13][:OBALKY_SEARCH_COVERS]
        if obalky is None or not todo:
            return

        def cover(isbn13: str) -> BookMetadata | None:
            try:
                return obalky.by_isbn(isbn13)
            except ServiceError:
                return None

        with ThreadPoolExecutor(max_workers=OBALKY_WORKERS) as pool:
            found = list(pool.map(cover, [r.isbn13 or "" for r in todo]))
        for result, hit in zip(todo, found, strict=True):
            if hit:
                result.cover_urls = [*hit.cover_urls, *result.cover_urls]

    def _run[T](self, fn: Callable[[Provider], T | None]) -> list[T | None]:
        def safe(p: Provider) -> T | None:
            try:
                return fn(p)
            except ServiceError as exc:
                # Never log the URL: it can carry the Google Books API key.
                cause = exc.__cause__
                log.warning(
                    "metadata provider failed",
                    extra={
                        "provider": p.name,
                        "reason": str(exc),
                        "upstream_status": exc.details.get("status"),
                        "cause": type(cause).__name__ if cause else None,
                    },
                )
                return None

        if not self.providers:
            return []
        with ThreadPoolExecutor(max_workers=len(self.providers)) as pool:
            return list(pool.map(safe, self.providers))


def merge(results: list[BookMetadata]) -> BookMetadata:
    by_source = {r.source: r for r in results}
    merged = BookMetadata(source="+".join(r.source for r in results))
    for field, order in FIELD_PRIORITY.items():
        for source in order:
            value = getattr(by_source.get(source), field, None) if source in by_source else None
            if value:
                setattr(merged, field, value)
                break
    covers: list[str] = []
    for source in COVER_PRIORITY:
        if source in by_source:
            covers.extend(u for u in by_source[source].cover_urls if u not in covers)
    merged.cover_urls = covers
    for r in results:
        merged.external_ids.update(r.external_ids)
        merged.links.extend(link for link in r.links if link not in merged.links)
    return merged
