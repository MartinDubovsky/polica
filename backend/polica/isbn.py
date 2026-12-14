"""ISBN normalization and validation."""

import re

_STRIP = re.compile(r"[\s\-–—_.]")


def clean(value: str) -> str:
    return _STRIP.sub("", value or "").upper()


def is_valid_isbn10(value: str) -> bool:
    if not re.fullmatch(r"\d{9}[\dX]", value):
        return False
    total = sum((10 - i) * (10 if c == "X" else int(c)) for i, c in enumerate(value))
    return total % 11 == 0


def is_valid_isbn13(value: str) -> bool:
    if not re.fullmatch(r"97[89]\d{10}", value):
        return False
    total = sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(value))
    return total % 10 == 0


def to_isbn13(isbn10: str) -> str:
    core = "978" + isbn10[:9]
    total = sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(core))
    return core + str((10 - total % 10) % 10)


def to_isbn10(isbn13: str) -> str | None:
    if not isbn13.startswith("978"):
        return None
    core = isbn13[3:12]
    total = sum((10 - i) * int(c) for i, c in enumerate(core))
    check = (11 - total % 11) % 11
    return core + ("X" if check == 10 else str(check))


def normalize(value: str) -> tuple[str, str | None] | None:
    """Return ``(isbn13, isbn10)`` for a valid ISBN-10 or ISBN-13, else ``None``."""
    v = clean(value)
    if is_valid_isbn13(v):
        return v, to_isbn10(v)
    if is_valid_isbn10(v):
        return to_isbn13(v), v
    return None
