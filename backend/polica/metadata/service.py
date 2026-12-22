"""Look up books in all enabled providers and merge the results."""

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from polica import genres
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
    "title": ("google_books", "open_library", "obalky_knih"),
    "subtitle": ("google_books", "open_library"),
    "authors": ("google_books", "open_library", "obalky_knih"),
    "publisher": ("google_books", "open_library", "obalky_knih"),
    "published_year": ("google_books", "open_library", "obalky_knih"),
    "language": ("google_books", "open_library"),
    "page_count": ("google_books", "open_library", "obalky_knih"),
    # Obálky knih: annotations written by Czech and Slovak libraries
    "description": ("obalky_knih", "google_books", "open_library"),
    "community_rating": ("obalky_knih",),
    "community_rating_count": ("obalky_knih",),
    "toc_text": ("obalky_knih",),
    "toc_url": ("obalky_knih",),
}
SUBJECT_SOURCES = ("google_books", "open_library")
# Covers: Obálky knih has the best scans for CZ/SK books, then Open Library, then Google.
COVER_PRIORITY = ("obalky_knih", "open_library", "google_books")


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

    def subjects(self, isbn13: str) -> list[str]:
        """Only the raw subjects of a book, from the catalogues that have any."""
        sources = [p for p in self.providers if p.name in SUBJECT_SOURCES]
        found = self._run(lambda p: p.by_isbn(isbn13), sources)
        return [s for r in found if r is not None for s in r.subjects]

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
                item.genres, item.subjects = genres.sort_out(item.subjects)
                out.append(item)
        out = out[: limit * 2]
        self._add_obalky(out)
        return out

    def _add_obalky(self, results: list[BookMetadata]) -> None:
        """Obálky knih cannot search by title: ask about the results with an ISBN."""
        obalky = next((p for p in self.providers if isinstance(p, ObalkyKnih)), None)
        isbns = list(dict.fromkeys(r.isbn13 for r in results if r.isbn13))
        if obalky is None or not isbns:
            return
        batches = [
            isbns[i : i + ObalkyKnih.MAX_BATCH] for i in range(0, len(isbns), ObalkyKnih.MAX_BATCH)
        ]

        def ask(batch: list[str]) -> dict[str, BookMetadata]:
            try:
                return obalky.records(batch)
            except ServiceError:
                log.warning("metadata provider failed", extra={"provider": obalky.name})
                return {}

        with ThreadPoolExecutor(max_workers=len(batches)) as pool:
            found = {isbn: rec for part in pool.map(ask, batches) for isbn, rec in part.items()}
        for result in results:
            rec = found.get(result.isbn13 or "")
            if rec is None:
                continue
            result.cover_urls = [*rec.cover_urls, *result.cover_urls]
            result.description = rec.description or result.description
            result.publisher = result.publisher or rec.publisher
            result.published_year = result.published_year or rec.published_year
            result.page_count = result.page_count or rec.page_count
            result.community_rating = rec.community_rating
            result.community_rating_count = rec.community_rating_count
            result.toc_text, result.toc_url = rec.toc_text, rec.toc_url
            result.links = [*result.links, *(u for u in rec.links if u not in result.links)]

    def _run[T](
        self, fn: Callable[[Provider], T | None], providers: list[Provider] | None = None
    ) -> list[T | None]:
        providers = self.providers if providers is None else providers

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

        if not providers:
            return []
        with ThreadPoolExecutor(max_workers=len(providers)) as pool:
            return list(pool.map(safe, providers))


def merge(results: list[BookMetadata]) -> BookMetadata:
    by_source = {r.source: r for r in results}
    merged = BookMetadata(source="+".join(r.source for r in results))
    for field, order in FIELD_PRIORITY.items():
        for source in order:
            value = getattr(by_source.get(source), field, None) if source in by_source else None
            if value:
                setattr(merged, field, value)
                break
    # a subtitle only fits the title it was written for
    obalky = by_source.get("obalky_knih")
    if obalky and not merged.subtitle and fold(obalky.title or "") == fold(merged.title or ""):
        merged.subtitle = obalky.subtitle
    # Google has the more reliable genre; topics of the others only add to it
    subjects = [
        s for name in SUBJECT_SOURCES if name in by_source for s in by_source[name].subjects
    ]
    merged.genres, topics = genres.sort_out(subjects)
    merged.subjects = list(dict.fromkeys(topics))[:15]
    covers: list[str] = []
    for source in COVER_PRIORITY:
        if source in by_source:
            covers.extend(u for u in by_source[source].cover_urls if u not in covers)
    merged.cover_urls = covers
    for r in results:
        merged.external_ids.update(r.external_ids)
        merged.links.extend(link for link in r.links if link not in merged.links)
    return merged
