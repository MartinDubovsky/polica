"""Book metadata providers.

* Google Books – best free coverage incl. Slovak/Czech; small cover thumbnails.
* Open Library – open data, covers; strong for English books.
* Obálky knih – covers for Czech and Slovak books; only for registered libraries.

Each provider returns ``BookMetadata`` or an empty list; network errors are
raised as ``UpstreamError`` and handled by the caller.
"""

import json
import re
from typing import Any, Protocol

from polica import isbn as isbnlib
from polica.metadata.http import SafeHttp
from polica.metadata.model import MARC_TO_ISO, BookMetadata, parse_year


def _with_keywords(url: str) -> str:
    """Obálky knih requires the reader's search phrase; there is none here."""
    url = url.replace("http://", "https://", 1)
    if "keywords=" in url:
        return url
    return f"{url}{'&' if '?' in url else '?'}keywords="


class Provider(Protocol):
    name: str

    def by_isbn(self, isbn13: str) -> BookMetadata | None: ...

    def search(self, query: str, limit: int) -> list[BookMetadata]: ...


def _str(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _lang2(value: Any) -> str | None:
    v = _str(value)
    if v and re.fullmatch(r"[a-z]{2}", v.lower()):
        return v.lower()
    return None


class GoogleBooks:
    name = "google_books"
    URL = "https://www.googleapis.com/books/v1/volumes"

    def __init__(self, http: SafeHttp, api_key: str | None) -> None:
        self.http = http
        self.api_key = api_key

    def _params(self, q: str, limit: int) -> dict[str, Any]:
        params: dict[str, Any] = {"q": q, "maxResults": max(1, min(limit, 40)), "printType": "all"}
        if self.api_key:
            params["key"] = self.api_key
        return params

    def by_isbn(self, isbn13: str) -> BookMetadata | None:
        data = self.http.get_json(self.URL, self._params(f"isbn:{isbn13}", 1))
        items = (data or {}).get("items") or []
        return self._parse(items[0]) if items else None

    def search(self, query: str, limit: int) -> list[BookMetadata]:
        data = self.http.get_json(self.URL, self._params(query, limit))
        return [m for m in (self._parse(i) for i in (data or {}).get("items") or []) if m.title]

    @staticmethod
    def _parse(item: dict[str, Any]) -> BookMetadata:
        info = item.get("volumeInfo") or {}
        ids = {i.get("type"): i.get("identifier") for i in info.get("industryIdentifiers") or []}
        isbn13 = isbn10 = None
        for raw in (ids.get("ISBN_13"), ids.get("ISBN_10")):
            norm = isbnlib.normalize(raw) if isinstance(raw, str) else None
            if norm:
                isbn13, isbn10 = norm
                break
        links = info.get("imageLinks") or {}
        covers = []
        for key in ("extraLarge", "large", "medium", "small", "thumbnail", "smallThumbnail"):
            url = _str(links.get(key))
            if url:
                url = url.replace("http://", "https://", 1).replace("&edge=curl", "")
                covers.append(url)
        page_count = info.get("pageCount")
        return BookMetadata(
            source="google_books",
            isbn13=isbn13,
            isbn10=isbn10,
            title=_str(info.get("title")),
            subtitle=_str(info.get("subtitle")),
            authors=[a for a in (info.get("authors") or []) if isinstance(a, str)],
            publisher=_str(info.get("publisher")),
            published_year=parse_year(info.get("publishedDate")),
            language=_lang2(info.get("language")),
            page_count=page_count if isinstance(page_count, int) and page_count > 0 else None,
            description=_str(info.get("description")),
            subjects=[c for c in (info.get("categories") or []) if isinstance(c, str)],
            cover_urls=covers,
            external_ids={"google_books": item["id"]} if isinstance(item.get("id"), str) else {},
        )


class OpenLibrary:
    name = "open_library"
    BOOKS_URL = "https://openlibrary.org/api/books"
    SEARCH_URL = "https://openlibrary.org/search.json"

    def __init__(self, http: SafeHttp) -> None:
        self.http = http

    def by_isbn(self, isbn13: str) -> BookMetadata | None:
        key = f"ISBN:{isbn13}"
        data = self.http.get_json(
            self.BOOKS_URL, {"bibkeys": key, "format": "json", "jscmd": "data"}
        )
        book = (data or {}).get(key)
        if not book:
            return None
        cover = book.get("cover") or {}
        covers = [u for u in (_str(cover.get(k)) for k in ("large", "medium", "small")) if u]
        ids = book.get("identifiers") or {}
        ext: dict[str, str] = {}
        if ids.get("openlibrary"):
            ext["open_library"] = str(ids["openlibrary"][0])
        url = _str(book.get("url"))
        pages = book.get("number_of_pages")
        return BookMetadata(
            source="open_library",
            isbn13=isbn13,
            isbn10=isbnlib.to_isbn10(isbn13),
            title=_str(book.get("title")),
            subtitle=_str(book.get("subtitle")),
            authors=[a["name"] for a in book.get("authors") or [] if _str(a.get("name"))],
            publisher=next(
                (p["name"] for p in book.get("publishers") or [] if _str(p.get("name"))), None
            ),
            published_year=parse_year(book.get("publish_date")),
            page_count=pages if isinstance(pages, int) and pages > 0 else None,
            subjects=[s["name"] for s in (book.get("subjects") or [])[:15] if _str(s.get("name"))],
            cover_urls=covers,
            external_ids=ext,
            links=[url] if url else [],
        )

    def search(self, query: str, limit: int) -> list[BookMetadata]:
        fields = "key,title,subtitle,author_name,first_publish_year,isbn,cover_i,language,publisher"
        data = self.http.get_json(
            self.SEARCH_URL, {"q": query, "limit": max(1, min(limit, 40)), "fields": fields}
        )
        results = []
        for doc in (data or {}).get("docs") or []:
            isbn13 = isbn10 = None
            for raw in doc.get("isbn") or []:
                norm = isbnlib.normalize(str(raw))
                if norm:
                    isbn13, isbn10 = norm
                    break
            langs = [MARC_TO_ISO.get(code) for code in doc.get("language") or []]
            cover_i = doc.get("cover_i")
            results.append(
                BookMetadata(
                    source="open_library",
                    isbn13=isbn13,
                    isbn10=isbn10,
                    title=_str(doc.get("title")),
                    subtitle=_str(doc.get("subtitle")),
                    authors=[a for a in doc.get("author_name") or [] if isinstance(a, str)],
                    publisher=next(iter(doc.get("publisher") or []), None),
                    published_year=doc.get("first_publish_year")
                    if isinstance(doc.get("first_publish_year"), int)
                    else None,
                    language=next((lang for lang in langs if lang), None),
                    cover_urls=[f"https://covers.openlibrary.org/b/id/{int(cover_i)}-L.jpg"]
                    if isinstance(cover_i, int)
                    else [],
                    external_ids={"open_library_work": str(doc["key"])} if doc.get("key") else {},
                )
            )
        return [r for r in results if r.title]


class ObalkyKnih:
    """Covers for Czech and Slovak books (by ISBN only; off by default).

    Obálky knih serves its API and its cover images only to registered libraries
    (by IP address or catalogue URL); everyone else gets 404. Enable it only with
    a registered IP address. Covers are downloaded once and stored.
    """

    name = "obalky_knih"
    URL = "https://cache.obalkyknih.cz/api/books"
    MAX_BATCH = 10

    def __init__(self, http: SafeHttp) -> None:
        self.http = http

    def covers(self, isbns: list[str]) -> dict[str, list[str]]:
        """Cover URLs by ISBN-13, for up to MAX_BATCH books in one request."""
        isbns = isbns[: self.MAX_BATCH]
        multi = json.dumps([{"isbn": i} for i in isbns], separators=(",", ":"))
        data = self.http.get_json(self.URL, {"multi": multi})
        out: dict[str, list[str]] = {}
        if not isinstance(data, list):
            return out
        for rec in data:
            if not isinstance(rec, dict):
                continue
            bib = rec.get("bibinfo")
            norm = isbnlib.normalize(str(bib.get("isbn", ""))) if isinstance(bib, dict) else None
            urls = [
                _with_keywords(url)
                for key in ("cover_preview510_url", "cover_medium_url")
                if (url := _str(rec.get(key)))
            ]
            if norm and norm[0] in isbns and urls:
                out[norm[0]] = urls
        return out

    def by_isbn(self, isbn13: str) -> BookMetadata | None:
        urls = self.covers([isbn13]).get(isbn13)
        if not urls:
            return None
        return BookMetadata(
            source="obalky_knih",
            isbn13=isbn13,
            isbn10=isbnlib.to_isbn10(isbn13),
            cover_urls=urls,
        )

    def search(self, query: str, limit: int) -> list[BookMetadata]:
        return []
