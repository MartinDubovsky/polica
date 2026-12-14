import io
from typing import Any

import httpx
from PIL import Image

from polica.metadata.providers import ObalkyKnih
from tests.conftest import Client, FakeUpstream


def _url(library: str, path: str) -> str:
    return f"/api/v1/libraries/{library}/{path}"


def _creator(c: Client, library: str, name: str) -> dict[str, Any]:
    r = c.post(_url(library, "creators"), json={"name": name})
    assert r.status_code == 201, r.text
    return r.json()


def _work(c: Client, library: str, title: str, creator_id: str) -> dict[str, Any]:
    r = c.post(
        _url(library, "works"),
        json={
            "title": title,
            "contributors": [{"creator_id": creator_id}],
            "subjects": ["Rozprávky"],
        },
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_work_edition_item(admin: Client, library: str) -> None:
    author = _creator(admin, library, "Antoine de Saint-Exupéry")
    work = _work(admin, library, "Malý princ", author["id"])
    assert work["contributors"] == [{"creator_id": author["id"], "role": "author"}]

    r = admin.post(
        _url(library, "editions"),
        json={"format": "print_book", "work_ids": [work["id"]], "isbn13": "978-80-556-0410-7"},
    )
    assert r.status_code == 201, r.text
    edition = r.json()
    assert edition["isbn13"] == "9788055604107"
    assert edition["isbn10"] == "805560410X"

    r = admin.post(
        _url(library, "items"),
        json={
            "edition_id": edition["id"],
            "signed": True,
            "price": "12.90",
            "currency": "EUR",
            "condition": "very_good",
            "acquired_on": "2024-12-24",
        },
    )
    assert r.status_code == 201, r.text
    assert r.json()["price"] == "12.90"

    holdings = admin.get(_url(library, "holdings/isbn/9788055604107")).json()
    assert len(holdings) == 1
    assert holdings[0]["work"]["title"] == "Malý princ"
    assert len(holdings[0]["items"]) == 1


def test_invalid_isbn(admin: Client, library: str) -> None:
    author = _creator(admin, library, "A")
    work = _work(admin, library, "T", author["id"])
    r = admin.post(
        _url(library, "editions"),
        json={"format": "print_book", "work_ids": [work["id"]], "isbn13": "9788055604108"},
    )
    assert r.status_code == 422


def test_version_conflict(admin: Client, library: str) -> None:
    author = _creator(admin, library, "A")
    r = admin.patch(_url(library, f"creators/{author['id']}"), json={"name": "B", "version": 1})
    assert r.status_code == 200
    assert r.json()["version"] == 2
    r = admin.patch(_url(library, f"creators/{author['id']}"), json={"name": "C", "version": 1})
    assert r.status_code == 409
    assert r.json()["error"]["details"]["current_version"] == 2


def test_unknown_fields_rejected(admin: Client, library: str) -> None:
    r = admin.post(_url(library, "rooms"), json={"name": "X", "library_id": "x"})
    assert r.status_code == 422


def test_delete_rules_and_restore(admin: Client, library: str) -> None:
    author = _creator(admin, library, "A")
    work = _work(admin, library, "T", author["id"])
    edition = admin.post(
        _url(library, "editions"), json={"format": "ebook", "work_ids": [work["id"]]}
    ).json()
    admin.post(_url(library, "items"), json={"edition_id": edition["id"], "kind": "digital"})

    r = admin.delete(_url(library, f"creators/{author['id']}"))
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "in_use"

    r = admin.delete(_url(library, f"works/{work['id']}"))
    assert r.status_code == 409
    assert r.json()["error"]["details"]["dependants"] == {"edition": 1}

    assert admin.delete(_url(library, f"works/{work['id']}?cascade=true")).status_code == 204
    assert admin.get(_url(library, "items")).json()["items"] == []
    trash = admin.get(_url(library, "works?deleted=true")).json()["items"]
    assert [w["id"] for w in trash] == [work["id"]]

    # undo the whole cascade at once
    history = admin.get(_url(library, "history")).json()
    group = history[0]["group_id"]
    assert {h["entity_type"] for h in history if h["group_id"] == group} == {
        "work",
        "edition",
        "item",
    }
    assert admin.post(_url(library, f"history/{group}/revert")).status_code == 200
    assert len(admin.get(_url(library, "items")).json()["items"]) == 1
    assert admin.post(_url(library, f"history/{group}/revert")).status_code == 409


def test_revert_update_and_conflict(admin: Client, library: str) -> None:
    author = _creator(admin, library, "Pôvodné meno")
    admin.patch(_url(library, f"creators/{author['id']}"), json={"name": "Nové", "version": 1})
    group = admin.get(_url(library, "history")).json()[0]["group_id"]
    admin.patch(_url(library, f"creators/{author['id']}"), json={"name": "Novšie", "version": 2})
    # a later change blocks reverting the earlier one
    r = admin.post(_url(library, f"history/{group}/revert"))
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "revert_conflict"
    latest = admin.get(_url(library, "history")).json()[0]["group_id"]
    assert admin.post(_url(library, f"history/{latest}/revert")).status_code == 200
    assert admin.get(_url(library, f"creators/{author['id']}")).json()["name"] == "Nové"


def test_duplicates(admin: Client, library: str) -> None:
    author = _creator(admin, library, "Božena Němcová")
    _work(admin, library, "Babička", author["id"])
    r = admin.get(
        _url(library, "duplicates"), params={"title": "BABICKA", "author": "bozena nemcova"}
    )
    assert [w["title"] for w in r.json()] == ["Babička"]
    r = admin.get(_url(library, "duplicates"), params={"title": "Babička", "author": "Iný autor"})
    assert r.json() == []


def _jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (300, 450), (143, 179, 224)).save(buf, "JPEG")
    return buf.getvalue()


def test_quick_add_with_metadata_and_cover(
    admin: Client, library: str, upstream: FakeUpstream
) -> None:
    upstream.json(
        "googleapis.com/books",
        {
            "items": [
                {
                    "id": "g1",
                    "volumeInfo": {
                        "title": "Malý princ",
                        "authors": ["Antoine de Saint-Exupéry"],
                        "publisher": "Slovart",
                        "publishedDate": "2015-03",
                        "language": "sk",
                        "pageCount": 96,
                        "industryIdentifiers": [{"type": "ISBN_13", "identifier": "9788055604107"}],
                        "imageLinks": {
                            "thumbnail": "http://books.google.com/books/content?id=g1&edge=curl"
                        },
                    },
                }
            ]
        },
    )
    upstream.add(
        "cache.obalkyknih.cz/api/cover",
        lambda r: httpx.Response(200, content=_jpeg(), headers={"content-type": "image/jpeg"}),
    )
    meta = admin.get(_url(library, "metadata/isbn/80-556-0410-X")).json()
    assert meta["title"] == "Malý princ"
    assert meta["isbn13"] == "9788055604107"
    assert meta["published_year"] == 2015
    assert meta["cover_urls"][0].startswith("https://cache.obalkyknih.cz/api/cover?")

    r = admin.post(
        _url(library, "books"),
        json={
            "work": {"title": meta["title"], "authors": meta["authors"], "series_name": "Klasika"},
            "edition": {
                "format": "print_book",
                "isbn": meta["isbn13"],
                "publisher": meta["publisher"],
                "page_count": meta["page_count"],
            },
            "cover_url": meta["cover_urls"][0],
            "item": {"condition": "good"},
        },
    )
    assert r.status_code == 201, r.text
    added = r.json()
    edition = admin.get(_url(library, f"editions/{added['edition_id']}")).json()
    assert edition["cover_id"]
    img = admin.get(_url(library, f"media/{edition['cover_id']}?size=200"))
    assert img.status_code == 200
    assert img.headers["content-type"] == "image/webp"

    # same author is reused on the next add
    r = admin.post(
        _url(library, "books"),
        json={
            "work": {"title": "Zem ľudí", "authors": ["antoine de saint-exupery"]},
            "edition": {"format": "print_book"},
        },
    )
    assert r.status_code == 201
    assert len(admin.get(_url(library, "creators")).json()["items"]) == 1

    # the whole quick add is one undoable operation
    assert admin.post(_url(library, f"history/{added['group_id']}/revert")).status_code == 409
    # (blocked: the author was used again since) – undo the second add first
    second = admin.get(_url(library, "history")).json()[0]["group_id"]
    assert admin.post(_url(library, f"history/{second}/revert")).status_code == 200
    assert admin.post(_url(library, f"history/{added['group_id']}/revert")).status_code == 200
    assert admin.get(_url(library, "works")).json()["items"] == []


def _gif(size: int) -> bytes:
    buf = io.BytesIO()
    Image.new("P", (size, size)).save(buf, "GIF", transparency=0)
    return buf.getvalue()


def test_obalky_knih_covers(admin: Client, library: str, upstream: FakeUpstream) -> None:
    upstream.json(
        "googleapis.com/books",
        {
            "items": [
                {
                    "id": "g1",
                    "volumeInfo": {
                        "title": "Kniha s obálkou",
                        "industryIdentifiers": [{"type": "ISBN_13", "identifier": "9788055604107"}],
                    },
                },
                {
                    "id": "g2",
                    "volumeInfo": {
                        "title": "Kniha bez obálky",
                        "industryIdentifiers": [{"type": "ISBN_13", "identifier": "9780747532699"}],
                    },
                },
                {"id": "g3", "volumeInfo": {"title": "Kniha bez ISBN"}},
            ]
        },
    )

    def cover(request: httpx.Request) -> httpx.Response:
        assert request.url.params["type"] == "medium"
        assert request.url.params["keywords"] == ""
        found = "9788055604107" in request.url.params["multi"]
        # a missing cover is a tiny transparent GIF, not a 404
        data = _jpeg() if found else _gif(1)
        kind = "image/jpeg" if found else "image/gif"
        return httpx.Response(200, content=data, headers={"content-type": kind})

    upstream.add("cache.obalkyknih.cz/api/cover", cover)

    # title search: covers for results with an ISBN
    results = admin.get(_url(library, "metadata/search?q=kniha")).json()
    by_title = {r["title"]: r["cover_urls"] for r in results}
    assert by_title["Kniha s obálkou"][0].startswith("https://cache.obalkyknih.cz/api/cover?")
    assert by_title["Kniha bez obálky"] == []
    assert by_title["Kniha bez ISBN"] == []

    # ISBN lookup: the placeholder is not offered as a cover
    meta = admin.get(_url(library, "metadata/isbn/9780747532699")).json()
    assert meta["cover_urls"] == []
    # and the cover preview of a placeholder is "not found"
    url = ObalkyKnih.cover_url("9780747532699")
    assert admin.get(_url(library, "metadata/cover"), params={"url": url}).status_code == 404


def test_upload_rejects_non_image(admin: Client, library: str) -> None:
    r = admin.http.post(
        _url(library, "media"),
        files={"file": ("x.jpg", b"<script>alert(1)</script>", "image/jpeg")},
        headers={"X-CSRF-Token": admin.csrf},
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "invalid_image"


def test_upload_strips_metadata(admin: Client, library: str) -> None:
    r = admin.http.post(
        _url(library, "media"),
        files={"file": ("x.jpg", _jpeg(), "image/jpeg")},
        headers={"X-CSRF-Token": admin.csrf},
    )
    assert r.status_code == 201, r.text
    body = admin.get(_url(library, f"media/{r.json()['id']}?size=full")).content
    assert body[:4] == b"RIFF"  # re-encoded as WebP


def test_cover_from_disallowed_host_is_ignored(
    admin: Client, library: str, upstream: FakeUpstream
) -> None:
    r = admin.post(
        _url(library, "books"),
        json={
            "work": {"title": "X"},
            "edition": {"format": "print_book"},
            "cover_url": "https://169.254.169.254/latest/meta-data",
        },
    )
    assert r.status_code == 201
    assert not upstream.requests


def test_cover_preview(
    admin: Client, library: str, upstream: FakeUpstream, outsider: Client
) -> None:
    upstream.add(
        "covers.openlibrary.org",
        lambda r: httpx.Response(200, content=_jpeg(), headers={"content-type": "image/jpeg"}),
    )
    url = "https://covers.openlibrary.org/b/isbn/9788055604107-L.jpg"
    r = admin.get(_url(library, "metadata/cover"), params={"url": url})
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "image/webp"
    img = Image.open(io.BytesIO(r.content))
    assert max(img.size) <= 400

    r = admin.get(_url(library, "metadata/cover"), params={"url": "https://evil.example/x.jpg"})
    assert r.status_code == 422
    assert outsider.get(_url(library, "metadata/cover"), params={"url": url}).status_code == 404
