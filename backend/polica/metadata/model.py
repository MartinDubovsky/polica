"""Normalized book metadata returned by providers."""

from pydantic import BaseModel, ConfigDict, Field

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
    links: list[str] = Field(default_factory=list)
    # readers' rating in an external catalogue (Obálky knih), 0–5
    community_rating: float | None = None
    community_rating_count: int | None = None
    toc_text: str | None = None  # scanned table of contents, as text
    toc_url: str | None = None  # the same as a PDF


def parse_year(value: object) -> int | None:
    if value is None:
        return None
    import re

    m = re.search(r"\b(1[0-9]{3}|20[0-9]{2})\b", str(value))
    return int(m.group(1)) if m else None
