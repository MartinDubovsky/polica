"""Readable and safe names of folders and files in the library directory."""

import re
import unicodedata
from pathlib import Path, PurePosixPath

DEFAULT_FOLDER = "{author}/{title} ({year})"
DEFAULT_NAME = "{title} - {author}"
FIELDS = ("author", "title", "year", "series", "series_position", "language", "publisher")
MAX_BYTES = 140  # of one name; file systems allow 255 including the suffix

_FORBIDDEN = re.compile(r'[\x00-\x1f\x7f/\\:*?"<>|]')
_RESERVED = re.compile(r"^(con|prn|aux|nul|com\d|lpt\d)(\..*)?$", re.I)
_FIELD = re.compile(r"\{([a-z_]*)\}")


def clean_name(value: str, limit: int = MAX_BYTES) -> str:
    """A name valid on Linux, macOS and Windows shares; empty when nothing is left."""
    text = unicodedata.normalize("NFC", value)
    text = "".join(c for c in text if unicodedata.category(c) not in ("Cf", "Cs", "Co", "Cn"))
    text = re.sub(r"\s*:\s+", " - ", text)
    text = _FORBIDDEN.sub(" ", text)
    text = " ".join(text.split()).strip(" .")
    while len(text.encode()) > limit:
        text = text[:-1].rstrip(" .")
    if _RESERVED.match(text):
        text = f"_{text}"
    return text


def check_template(template: str, *, folders: bool) -> bool:
    """Known fields only, no way out of the library, the title present somewhere."""
    if any(name not in FIELDS for name in _FIELD.findall(template)):
        return False
    rest = _FIELD.sub("", template)
    if "{" in rest or "}" in rest or "\\" in rest:
        return False
    parts = template.split("/")
    if not folders and len(parts) > 1:
        return False
    return "{title}" in template and all(p.strip(" .") for p in parts) and len(parts) <= 6


def fill(template: str, values: dict[str, str]) -> PurePosixPath:
    """The template with cleaned values; empty brackets and separators disappear."""
    out: list[str] = []
    for part in template.split("/"):
        text = _FIELD.sub(lambda m: clean_name(values.get(m.group(1), "")), part)
        text = re.sub(r"\(\s*\)|\[\s*\]", "", text)
        text = re.sub(r"^\s*[-–,.]+\s+|\s+[-–,]+\s*$", "", text)
        if name := clean_name(text):
            out.append(name)
    return PurePosixPath(*(out or ["_"]))


def inside(root: Path, relative: str) -> Path:
    """An absolute path of a stored file; anything outside ``root`` is refused."""
    base = root.resolve()
    path = (base / relative).resolve()
    if not relative or path == base or not path.is_relative_to(base):
        raise ValueError("path outside of the library")
    return path
