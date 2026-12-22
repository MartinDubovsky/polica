"""Recognise a file and read what it says about the book."""

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from polica import isbn as isbnlib
from polica.metadata.model import MARC_TO_ISO, parse_year

FORMATS = ("epub", "pdf", "mp3", "m4b")
EBOOKS = ("epub", "pdf")
AUDIO = ("mp3", "m4b")
SUFFIXES = {".epub": "epub", ".pdf": "pdf", ".mp3": "mp3", ".m4b": "m4b", ".m4a": "m4b"}

MAX_CHAPTERS = 2000
MAX_COVER = 20 * 1024 * 1024


class FileProblem(Exception):
    """The file cannot be taken in; ``code`` is translated in the UI."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(message or code)
        self.code = code


@dataclass
class Probe:
    """What a file says about itself. ``strong`` means the title and authors come
    from proper book metadata (an EPUB package or audio tags), not from a guess."""

    format: str
    title: str | None = None
    subtitle: str | None = None
    authors: list[str] = field(default_factory=list)
    translators: list[str] = field(default_factory=list)
    narrators: list[str] = field(default_factory=list)
    publisher: str | None = None
    year: int | None = None
    language: str | None = None
    description: str | None = None
    subjects: list[str] = field(default_factory=list)
    series: str | None = None
    series_position: float | None = None
    isbn: str | None = None  # stated in the metadata
    text_isbn: str | None = None  # found in the text: may belong to another edition
    page_count: int | None = None
    duration: float | None = None
    chapters: list[dict[str, Any]] = field(default_factory=list)
    cover: bytes | None = None
    strong: bool = False
    # audio only: the name and number of this track
    track_title: str | None = None
    track: int | None = None
    disc: int | None = None


def detect(path: Path) -> str:
    """The format by the file's content; the extension only says what to expect."""
    with path.open("rb") as f:
        head = f.read(64)
    if head[:4] == b"PK\x03\x04":
        from polica.files import epub

        if epub.is_epub(path):
            return "epub"
        raise FileProblem("unsupported_format")
    if b"%PDF-" in head:
        return "pdf"
    if head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in (b"aax ", b"aaxc"):
            raise FileProblem("drm")
        return "m4b"
    if head[:3] == b"ID3" or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0):
        return "mp3"
    raise FileProblem("unsupported_format")


def probe(path: Path) -> Probe:
    """Read a file; raises :class:`FileProblem` when it is damaged or protected."""
    from polica.files import audio, epub, pdf

    fmt = detect(path)
    match fmt:
        case "epub":
            return epub.read(path)
        case "pdf":
            return pdf.read(path)
        case "mp3":
            return audio.read_mp3(path)
        case _:
            return audio.read_mp4(path)


# ---------------------------------------------------------------- shared helpers

_TAG = re.compile(r"<[^>]{0,2000}>")
_SPACE = re.compile(r"[ \t\u00a0]+")


def clean(value: str | None, limit: int = 500) -> str | None:
    """One line of text, or None."""
    if not value:
        return None
    text = " ".join(value.replace("\x00", " ").split())
    return text[:limit].strip() or None


def clean_text(value: str | None, limit: int = 10_000) -> str | None:
    """Longer text (a description), with HTML markup removed."""
    if not value:
        return None
    import html

    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>", "\n", value.replace("\x00", ""))
    text = html.unescape(_TAG.sub("", text))
    lines = [_SPACE.sub(" ", line).strip() for line in text.splitlines()]
    joined = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return joined[:limit] or None


def names(value: str | None) -> list[str]:
    """People in a free-text field: "Verne, Jules & Neville, Édouard" → two names."""
    out: list[str] = []
    value = " ".join((value or "")[:20_000].split())[:2000]
    for part in re.split(r"\s*(?:;|&|/|\band\b|\ba\b(?=\s+[A-ZÀ-Ž]))\s*", value):
        name = clean(part, 300)
        if not name:
            continue
        if name.count(",") == 1:
            last, first = (p.strip() for p in name.split(","))
            # "Verne, Jules" is one person; "Jules Verne, Édouard Neville" are two
            if first and last:
                if " " in last and " " in first:
                    out += [last, first]
                    continue
                name = f"{first} {last}"
        elif name.count(",") > 1:
            out += [n for p in name.split(",") if (n := clean(p, 300))]
            continue
        out.append(name.strip(", "))
    return list(dict.fromkeys(n for n in out if n))[:20]


_ISO3 = {**MARC_TO_ISO, "slk": "sk", "ces": "cs", "deu": "de", "fra": "fr", "nld": "nl"}


def language(value: str | None) -> str | None:
    if not value:
        return None
    code = value.strip().replace("_", "-").split("-")[0].lower()
    code = _ISO3.get(code, code)
    return code if re.fullmatch(r"[a-z]{2}", code) else None


def year(value: str | None) -> int | None:
    found = parse_year(value)
    # epub tools write 0101-01-01 or the conversion date; the plain check is enough
    return found if found and 1400 <= found <= 2100 else None


def number(value: str | None) -> int | None:
    m = re.match(r"\s*(\d{1,5})", value or "")
    return int(m.group(1)) if m else None


_ISBN_TEXT = re.compile(
    r"ISBN(?:[-\s]?1[03])?[^0-9]{0,20}((?:97[89][-–\s]?)?(?:\d[-–\s]?){9}[\dXx])", re.I
)


def isbn_in_text(text: str) -> str | None:
    """The first valid ISBN written in the text next to the word ISBN."""
    for m in _ISBN_TEXT.finditer(text):
        norm = isbnlib.normalize(m.group(1))
        if norm:
            return norm[0]
    return None


def isbn_of(value: str | None) -> str | None:
    if not value:
        return None
    text = re.sub(r"(?i)^(urn:)?isbn[:\s]*", "", value.strip())
    norm = isbnlib.normalize(text)
    return norm[0] if norm else None
