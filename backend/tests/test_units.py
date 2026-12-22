import gzip
import json
import re
from pathlib import Path

import httpx
import pytest

from polica import isbn
from polica.config import Settings
from polica.db import uuid7
from polica.metadata.http import SafeHttp, host_allowed
from polica.metadata.model import BookMetadata
from polica.metadata.service import MetadataService, merge
from polica.services.errors import InvalidInput
from polica.text import fold

REPO = Path(__file__).resolve().parents[2]


def test_isbn() -> None:
    assert isbn.normalize("80-556-0410-x") == ("9788055604107", "805560410X")
    assert isbn.normalize("978 80 556 0410 7") == ("9788055604107", "805560410X")
    assert isbn.normalize("0-306-40615-2") == ("9780306406157", "0306406152")
    assert isbn.normalize("9790000000001") is None or isbn.normalize("9790000000001")[1] is None
    assert isbn.normalize("1234567890") is None
    assert isbn.normalize("") is None


def test_fold() -> None:
    assert fold("  Knižnica  ĽUDÍ ") == "kniznica ludi"


def test_uuid7_monotonic() -> None:
    ids = [uuid7() for _ in range(2000)]
    assert ids == sorted(ids)
    assert all(u.version == 7 for u in ids[:10])


@pytest.mark.parametrize(
    ("url", "ok"),
    [
        ("https://www.googleapis.com/books/v1/volumes", True),
        ("https://covers.openlibrary.org/b/id/1-L.jpg", True),
        ("https://ia800.us.archive.org/x.jpg", True),
        ("https://cache.obalkyknih.cz/api/books", True),
        ("https://obalky.cvtisr.sk/file/cover/1/medium", True),
        ("https://www.cvtisr.sk/", False),
        ("http://www.googleapis.com/books", False),
        ("https://evil-googleapis.com/", False),
        ("https://googleapis.com.evil.org/", False),
        ("https://user:pw@openlibrary.org/", False),
        ("https://openlibrary.org:8080/", False),
        ("https://169.254.169.254/", False),
        ("file:///etc/passwd", False),
    ],
)
def test_host_allowlist(url: str, ok: bool) -> None:
    assert host_allowed(url) is ok


def test_redirect_to_disallowed_host_blocked() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"location": "http://127.0.0.1/admin"})

    http = SafeHttp(user_agent="t", timeout=1, transport=httpx.MockTransport(handler))
    with pytest.raises(InvalidInput):
        http.get_json("https://openlibrary.org/api/books")


def test_gzip_response_is_decoded_once() -> None:
    body = gzip.compress(json.dumps({"items": []}).encode())

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-encoding": "gzip", "content-type": "application/json"},
            content=body,
        )

    http = SafeHttp(user_agent="t", timeout=1, transport=httpx.MockTransport(handler))
    assert http.get_json("https://www.googleapis.com/books/v1/volumes") == {"items": []}


def test_provider_failure_logs_reason(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": "quota"})

    http = SafeHttp(user_agent="t", timeout=1, transport=httpx.MockTransport(handler))
    settings = Settings(data_dir=tmp_path, google_books_api_key="secret-key")
    with caplog.at_level("WARNING"):
        assert MetadataService(settings, http=http).search("anything") == []
    failures = [r for r in caplog.records if r.getMessage() == "metadata provider failed"]
    assert {r.provider for r in failures} >= {"google_books", "open_library"}  # type: ignore[attr-defined]
    assert {r.upstream_status for r in failures} == {429}  # type: ignore[attr-defined]
    assert "secret-key" not in caplog.text


def test_merge_priorities() -> None:
    g = BookMetadata(source="google_books", title="G", page_count=100, cover_urls=["https://g"])
    o = BookMetadata(source="open_library", title="O", publisher="P", cover_urls=["https://o"])
    k = BookMetadata(source="obalky_knih", cover_urls=["https://k"])
    m = merge([g, o, k])
    assert m.title == "G"
    assert m.publisher == "P"
    assert m.cover_urls == ["https://k", "https://o", "https://g"]


def test_changelogs_consistent() -> None:
    """All four changelog translations list the same versions in the same order."""
    versions = {}
    for lang in ("sk", "en", "de", "es"):
        text = (REPO / "changelog" / f"{lang}.md").read_text(encoding="utf-8")
        versions[lang] = re.findall(r"^## (\d{4}\.\d{2}\.\d{2}(?:\.\d+)?)", text, re.M)
    assert versions["sk"] == versions["en"] == versions["de"] == versions["es"]
