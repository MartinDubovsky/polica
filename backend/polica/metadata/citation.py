"""Bibliographic data from an Obálky knih record.

Besides ``bib_title``, ``bib_author`` and ``bib_year`` (often missing), a record
has a citation in the ČSN ISO 690 style, which also names the publisher and pages:

    SURNAME, Given a Given SURNAME. <i>Title: subtitle. </i>First edition.
    Place: Publisher, 2015, 246 s. ISBN …
"""

import html
import re
from dataclasses import dataclass, field
from typing import Any

from polica.metadata.model import parse_year

MAX_LENGTH = 3000  # longer citations are not worth parsing
PARTICLES = {"de", "del", "della", "der", "di", "da", "du", "la", "le", "van", "von", "zu", "ten"}


@dataclass
class Bibliography:
    title: str | None = None
    subtitle: str | None = None
    authors: list[str] = field(default_factory=list)
    publisher: str | None = None
    published_year: int | None = None
    page_count: int | None = None


def _text(value: Any) -> str:
    if not isinstance(value, str) or len(value) > MAX_LENGTH:
        return ""
    return re.sub(r"\s+", " ", html.unescape(value)).strip()


def _surname(name: str) -> str:
    """SAINT-EXUPÉRY → Saint-Exupéry; names not in capitals stay as they are."""
    words = [w.title() if len(w) > 1 and w.isupper() else w for w in name.split()]
    return " ".join(
        w.lower() if w.lower() in PARTICLES and i < len(words) - 1 else w
        for i, w in enumerate(words)
    )


def _authors(value: str) -> list[str]:
    """The names in front of the title: only the first one starts with the surname."""
    value = re.sub(r"\((?:eds?|ed\.|eds\.)\)|\bet al\b\.?|\ba kol\b\.?", "", value)
    value = value.strip(" ,")
    if not re.search(r"\b\w\.$", value):  # the full stop of an initial belongs to the name
        value = value.rstrip(". ")
    parts = [p.strip() for p in re.split(r",| a | and ", value) if p.strip()]
    if len(parts) < 2 or not parts[0].isupper():
        return []  # an institution, or no author at all
    names = [f"{parts[1]} {_surname(parts[0])}", *(_surname(p) for p in parts[2:])]
    return list(dict.fromkeys(names))[:20]


def _plain_authors(value: str) -> list[str]:
    """``bib_author``: a name as people write it, or "Surname, Given, 1900-1944"."""
    names = []
    for name in value.split(";"):
        parts = [p.strip() for p in name.split(",") if p.strip() and not re.search(r"\d", p)]
        if len(parts) == 2 and " " not in parts[0]:
            parts = [f"{parts[1]} {parts[0]}"]
        names += parts
    return list(dict.fromkeys(names))[:20]


def _split_title(value: str, separator: str) -> tuple[str | None, str | None]:
    title, _, subtitle = value.partition(" / ")[0].partition(separator)
    return title.strip(" /:") or None, subtitle.strip(" /:.") or None


def bibliography(rec: dict[str, Any]) -> Bibliography:
    out = Bibliography()
    before, italic, rest = _text(rec.get("csn_iso_690")).partition("<i>")
    cited, _, after = rest.partition("</i>")
    cited_title, cited_subtitle = _split_title(cited.strip().removesuffix("."), ": ")

    out.title, out.subtitle = _split_title(_text(rec.get("bib_title")), " : ")
    if out.title is None:
        out.title = cited_title
    if out.subtitle is None and out.title == cited_title:
        out.subtitle = cited_subtitle

    out.authors = (_authors(before) if italic else []) or _plain_authors(
        _text(rec.get("bib_author"))
    )
    # "Place: Publisher, 2015"; the year may be written as [2015] or c2015
    imprint = re.search(r"[^.:]+: ([^:]{1,200}?), [^\d\s]{0,3}(\d{4})\b", after)
    if imprint:
        out.publisher = imprint[1].strip(" []") or None
    out.published_year = parse_year(_text(rec.get("bib_year"))) or (
        parse_year(imprint[2]) if imprint else None
    )
    pages = re.search(r"\b(\d{1,5})\]? ?(?:s|str|stran|strana|strany|strán)\b", after)
    if pages and int(pages[1]) > 0:
        out.page_count = int(pages[1])
    return out
