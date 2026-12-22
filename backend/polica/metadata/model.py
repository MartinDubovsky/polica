"""Normalized book metadata returned by providers."""

import re
from typing import Annotated
from urllib.parse import quote

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from polica.genres import Genre

# MARC language codes used by Open Library → ISO 639-1
MARC_TO_ISO = {
    "slo": "sk",
    "cze": "cs",
    "eng": "en",
    "ger": "de",
    "spa": "es",
    "fre": "fr",
    "pol": "pl",
    "hun": "hu",
    "rus": "ru",
    "ita": "it",
    "ukr": "uk",
    "por": "pt",
    "dut": "nl",
    "swe": "sv",
    "nor": "no",
    "dan": "da",
    "fin": "fi",
    "lat": "la",
    "jpn": "ja",
    "chi": "zh",
    "hrv": "hr",
    "srp": "sr",
    "slv": "sl",
    "rum": "ro",
}


MAX_LINK = 1000


def clean_link(url: str | None) -> str | None:
    """A link the library accepts, or nothing: catalogues have some with spaces in them."""
    url = re.sub(r"\s", lambda c: quote(c.group()), (url or "").strip())
    return url if re.match(r"https?://.", url) and len(url) <= MAX_LINK else None


def _clean_links(urls: list[str]) -> list[str]:
    return list(dict.fromkeys(link for url in urls if (link := clean_link(url))))


class BookMetadata(BaseModel):
    # Responses always contain every field, so clients need no undefined checks.
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    source: str
    isbn13: str | None = None
    isbn10: str | None = None
    title: str | None = None
    subtitle: str | None = None
    authors: list[str] = Field(default_factory=list)
    publisher: str | None = None
    published_year: int | None = None
    language: str | None = None
    page_count: int | None = None
    description: str | None = None
    genres: list[Genre] = Field(default_factory=list)  # recognized in the subjects
    subjects: list[str] = Field(default_factory=list)  # the other topics
    cover_urls: list[str] = Field(default_factory=list)  # best quality first
    external_ids: dict[str, str] = Field(default_factory=dict)
    links: Annotated[list[str], AfterValidator(_clean_links)] = Field(default_factory=list)
    # readers' rating in an external catalogue (Obálky knih), 0–5
    community_rating: float | None = None
    community_rating_count: int | None = None
    toc_text: str | None = None  # scanned table of contents, as text
    # the same as a PDF
    toc_url: Annotated[str | None, AfterValidator(clean_link)] = None


def parse_year(value: object) -> int | None:
    if value is None:
        return None
    m = re.search(r"\b(1[0-9]{3}|20[0-9]{2})\b", str(value))
    return int(m.group(1)) if m else None
