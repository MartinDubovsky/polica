"""Text helpers."""

import unicodedata


def fold(value: str) -> str:
    """Case- and diacritics-insensitive form for matching (``Knižnica`` → ``kniznica``)."""
    decomposed = unicodedata.normalize("NFKD", value)
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(stripped.casefold().split())
