import io
import json
from typing import Any

import httpx
from PIL import Image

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
    upstream.json(
        "cache.obalkyknih.cz/api/books",
        [
            {
                "bibinfo": {"isbn": "9788055604107"},
                "cover_medium_url": "https://cache.obalkyknih.cz/file/cover/1/medium",
            }
        ],
    )
    upstream.add(
        "cache.obalkyknih.cz/file",
        lambda r: httpx.Response(200, content=_jpeg(), headers={"content-type": "image/jpeg"}),
    )
    meta = admin.get(_url(library, "metadata/isbn/80-556-0410-X")).json()
    assert meta["title"] == "Malý princ"
    assert meta["isbn13"] == "9788055604107"
    assert meta["published_year"] == 2015
    assert meta["cover_urls"][0] == "https://cache.obalkyknih.cz/file/cover/1/medium?keywords="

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

    def books(request: httpx.Request) -> httpx.Response:
        asked = json.loads(request.url.params["multi"])
        assert {"isbn": "9788055604107"} in asked
        assert {"isbn": "9780747532699"} in asked
        records = [
            {
                "bibinfo": {"isbn": "978-80-556-0410-7"},
                "cover_preview510_url": "http://cache.obalkyknih.cz/file/cover/1/preview510",
                "cover_medium_url": "https://cache.obalkyknih.cz/file/cover/1/medium",
            },
            {"bibinfo": {"isbn": "9780747532699"}, "flag_bare_record": 1},
        ]
        return httpx.Response(200, json=records)

    upstream.add("cache.obalkyknih.cz/api/books", books)
    # a cover the service has no image for comes back as a tiny transparent GIF
    upstream.add(
        "cache.obalkyknih.cz/file/cover/2",
        lambda r: httpx.Response(200, content=_gif(1), headers={"content-type": "image/gif"}),
    )

    # title search: covers for results with an ISBN, in one request
    results = admin.get(_url(library, "metadata/search?q=kniha")).json()
    by_title = {r["title"]: r["cover_urls"] for r in results}
    assert by_title["Kniha s obálkou"][:2] == [
        "https://cache.obalkyknih.cz/file/cover/1/preview510?keywords=",
        "https://cache.obalkyknih.cz/file/cover/1/medium?keywords=",
    ]
    assert by_title["Kniha bez obálky"] == []
    assert by_title["Kniha bez ISBN"] == []
    assert sum("obalkyknih.cz/api" in str(r.url) for r in upstream.requests) == 1

    # the placeholder GIF is "not found", not a cover
    url = "https://cache.obalkyknih.cz/file/cover/2/medium?keywords="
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


def test_cover_photo_straightened_and_added(admin: Client, library: str) -> None:
    # a cover photographed at an angle: the marked corners are cut out and squared
    buf = io.BytesIO()
    img = Image.new("RGB", (800, 600), (240, 240, 240))
    img.paste((40, 60, 120), (200, 100, 500, 550))
    img.save(buf, "JPEG")
    corners = [[0.25, 1 / 6], [0.625, 1 / 6], [0.625, 0.9166], [0.25, 0.9166]]
    r = admin.http.post(
        _url(library, "media") + "?kind=cover",
        files={"file": ("c.jpg", buf.getvalue(), "image/jpeg")},
        data={"corners": json.dumps(corners)},
        headers={"X-CSRF-Token": admin.csrf},
    )
    assert r.status_code == 201, r.text
    media = r.json()
    assert (media["width"], media["height"]) == (300, 450)
    full = Image.open(
        io.BytesIO(admin.get(_url(library, f"media/{media['id']}?size=full")).content)
    )
    red, _, blue = full.convert("RGB").getpixel((150, 225))  # type: ignore[misc]
    assert blue > 100  # only the blue cover is left
    assert red < 80

    for bad in ("[[0,0],[1,0],[1,1]]", "[[0,0],[2,0],[1,1],[0,1]]", "nonsense"):
        r = admin.http.post(
            _url(library, "media") + "?kind=cover",
            files={"file": ("c.jpg", buf.getvalue(), "image/jpeg")},
            data={"corners": bad},
            headers={"X-CSRF-Token": admin.csrf},
        )
        assert r.status_code == 422, bad

    r = admin.post(
        _url(library, "books"),
        json={"work": {"title": "Odfotená"}, "cover_id": media["id"], "item": {}},
    )
    assert r.status_code == 201, r.text
    edition = admin.get(_url(library, f"editions/{r.json()['edition_id']}")).json()
    assert edition["cover_id"] == media["id"]


def test_cover_id_from_another_library_is_refused(
    admin: Client, library: str, outsider: Client
) -> None:
    own = outsider.get("/api/v1/libraries").json()[0]["id"]
    r = outsider.http.post(
        _url(own, "media") + "?kind=cover",
        files={"file": ("x.jpg", _jpeg(), "image/jpeg")},
        headers={"X-CSRF-Token": outsider.csrf},
    )
    assert r.status_code == 201, r.text
    theirs = r.json()["id"]
    r = admin.post(_url(library, "books"), json={"work": {"title": "Cudzia"}, "cover_id": theirs})
    assert r.status_code == 422
