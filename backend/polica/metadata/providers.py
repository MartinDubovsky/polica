"""Book metadata providers.

* Google Books – best free coverage incl. Slovak/Czech; small cover thumbnails.
* Open Library – open data, covers; strong for English books.
* Obálky knih – covers and records of Czech and Slovak books; only for registered libraries.

Each provider returns ``BookMetadata`` or an empty list; network errors are
raised as ``UpstreamError`` and handled by the caller.
"""

import json
import logging
import re
from html.parser import HTMLParser
from typing import Any, Protocol

from polica import isbn as isbnlib
from polica.metadata.citation import bibliography
from polica.metadata.http import SafeHttp
from polica.metadata.model import MARC_TO_ISO, BookMetadata, parse_year
from polica.services.errors import ServiceError

log = logging.getLogger(__name__)


def _with_keywords(url: str) -> str:
    """Obálky knih requires the reader's search phrase; there is none here."""
    url = url.replace("http://", "https://", 1)
    if "keywords=" in url:
        return url
    return f"{url}{'&' if '?' in url else '?'}keywords="


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except TypeError, ValueError:
        return None
    return number if number == number else None  # not NaN


def _obalky_rating(rec: dict[str, Any]) -> tuple[float | None, int | None]:
    """Average 0–5 and the number of ratings.

    Obálky knih rates 0–100: the sum over the count is the most precise average
    (``rating_avg5`` is rounded to one decimal, and comes as a string).
    """
    count = _number(rec.get("rating_count"))
    if not count or count < 1:
        return None, None
    avg = None
    if (total := _number(rec.get("rating_sum"))) is not None:
        avg = total / count / 20
    elif (avg100 := _number(rec.get("rating_avg100"))) is not None:
        avg = avg100 / 20
    else:
        avg = _number(rec.get("rating_avg5"))
    if avg is None:
        return None, None
    return round(min(max(avg, 0.0), 5.0), 2), int(count)


def _obalky_links(rec: dict[str, Any]) -> list[str]:
    """The book's page on Obálky knih, then its pages in other catalogues."""
    links: list[str] = []
    if backlink := _str(rec.get("backlink_url")):
        links.append(backlink.replace("http://", "https://", 1))
    ext = rec.get("ext_link")
    if isinstance(ext, dict):
        for site in ext.values():
            url = _str(site.get("url")) if isinstance(site, dict) else None
            if url and url.startswith("https://") and len(url) <= 1000 and url not in links:
                links.append(url)
    return links


class _TextOnly(HTMLParser):
    BLOCKS = frozenset({"p", "br", "div", "li", "tr", "h1", "h2", "h3", "h4"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in self.BLOCKS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def _html_text(value: Any) -> str | None:
    """Plain text of an HTML annotation (no markup is ever stored)."""
    if not isinstance(value, str) or not value.strip():
        return None
    parser = _TextOnly()
    parser.feed(value)
    parser.close()
    return _clean_text("".join(parser.parts))


def _clean_text(value: str | None) -> str | None:
    if not value:
        return None
    value = value.replace("\ufeff", "")  # byte order mark of scanned contents
    lines = [re.sub(r"[ \t\u00a0]+", " ", line).strip() for line in value.splitlines()]
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return text[:20000] or None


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
    """Covers, readers' ratings, annotations, tables of contents and basic
    bibliographic data of Czech and Slovak books (by ISBN only; off by default).

    Obálky knih serves its API and its files only to registered libraries (by IP
    address or catalogue URL); everyone else gets 404. Enable it only with a
    registered IP address. Covers are downloaded once and stored.
    """

    name = "obalky_knih"
    URL = "https://cache.obalkyknih.cz/api/books"
    MAX_BATCH = 10

    def __init__(self, http: SafeHttp) -> None:
        self.http = http

    def records(self, isbns: list[str], *, toc: bool = False) -> dict[str, BookMetadata]:
        """Everything Obálky knih knows, by ISBN-13, for up to MAX_BATCH books.

        With ``toc`` the text of a scanned table of contents is downloaded too
        (one more request per book that has one).
        """
        isbns = isbns[: self.MAX_BATCH]
        multi = json.dumps([{"isbn": i} for i in isbns], separators=(",", ":"))
        data = self.http.get_json(self.URL, {"multi": multi})
        out: dict[str, BookMetadata] = {}
        if not isinstance(data, list):
            return out
        for rec in data:
            if not isinstance(rec, dict):
                continue
            bib = rec.get("bibinfo")
            norm = isbnlib.normalize(str(bib.get("isbn", ""))) if isinstance(bib, dict) else None
            if not norm or norm[0] not in isbns:
                continue
            meta = self._parse(rec, norm)
            if toc and not meta.toc_text and (url := _str(rec.get("toc_text_url"))):
                try:
                    meta.toc_text = _clean_text(self.http.get_text(_with_keywords(url)))
                except ServiceError:
                    # the cover and the rest are still good
                    log.warning("table of contents not available", extra={"provider": self.name})
            if (
                meta.title
                or meta.cover_urls
                or meta.community_rating is not None
                or meta.description
                or (meta.toc_text or meta.toc_url)
            ):
                out[norm[0]] = meta
        return out

    def _parse(self, rec: dict[str, Any], norm: tuple[str, str | None]) -> BookMetadata:
        covers = [
            _with_keywords(url)
            for key in ("cover_preview510_url", "cover_medium_url")
            if (url := _str(rec.get(key)))
        ]
        rating, count = _obalky_rating(rec)
        annotation = rec.get("annotation")
        if isinstance(annotation, dict):
            annotation = annotation.get("html") or annotation.get("text")
        toc_url = _str(rec.get("toc_pdf_url"))
        bib = bibliography(rec)
        return BookMetadata(
            source="obalky_knih",
            isbn13=norm[0],
            isbn10=norm[1],
            title=bib.title,
            subtitle=bib.subtitle,
            authors=bib.authors,
            publisher=bib.publisher,
            published_year=bib.published_year,
            page_count=bib.page_count,
            cover_urls=covers,
            description=_html_text(annotation),
            community_rating=rating,
            community_rating_count=count,
            toc_text=_clean_text(_str(rec.get("toc_full_text"))),
            toc_url=_with_keywords(toc_url) if toc_url else None,
            links=_obalky_links(rec),
        )

    def by_isbn(self, isbn13: str) -> BookMetadata | None:
        return self.records([isbn13], toc=True).get(isbn13)

    def search(self, query: str, limit: int) -> list[BookMetadata]:
        return []
