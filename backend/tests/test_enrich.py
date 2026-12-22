"""Obálky knih: readers' ratings, annotations, tables of contents and links,
on lookup, on adding a book and when filling in books already in the library."""

import io
import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from PIL import Image

from polica.metadata.providers import ObalkyKnih
from tests.conftest import Client, FakeUpstream, invite_and_register
from tests.test_csv_import import sse

ISBN_A = "9788055604107"
ISBN_B = "9780747532699"
ISBN_C = "9788025702451"  # not known to Obálky knih


def _url(library: str, path: str) -> str:
    return f"/api/v1/libraries/{library}/{path}"


def _jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (300, 450), (30, 60, 120)).save(buf, "JPEG")
    return buf.getvalue()


def _record(isbn: str, n: int, **extra: Any) -> dict[str, Any]:
    return {
        "bibinfo": {"isbn": isbn},
        "backlink_url": f"http://www.obalkyknih.cz/view?isbn={isbn}",
        "cover_medium_url": f"https://cache.obalkyknih.cz/file/cover/{n}/medium",
        **extra,
    }


RECORDS = {
    ISBN_A: _record(
        ISBN_A,
        1,
        # as Obálky knih sends it: 0–100 ratings, averages as rounded strings
        rating_count=31,
        rating_sum=2641,
        rating_avg100="85",
        rating_avg5="4.3",
        ext_link={
            "databazeknih": {
                "url": "https://www.databazeknih.cz/knihy/maly-princ-1",
                "fullname": "Databázeknih.cz",
            },
            "cbdb": {"url": "https://www.cbdb.cz/kniha-1-maly-princ", "fullname": "ČBDB"},
            "unsafe": {"url": "javascript:alert(1)"},
            "broken": "not a dict",
        },
        annotation={
            "html": "<p>Príbeh o&nbsp;malom princovi.</p><p>Pre deti aj dospelých.</p>",
            "source": "Knihovna",
        },
        toc_text_url="https://cache.obalkyknih.cz/file/toc/1/text",
        toc_pdf_url="http://cache.obalkyknih.cz/file/toc/1/pdf",
    ),
    ISBN_B: _record(ISBN_B, 2, rating_count=4, rating_sum=320),  # 0–100 ratings
}


def _obalky(upstream: FakeUpstream) -> None:
    def books(request: httpx.Request) -> httpx.Response:
        asked = [a["isbn"] for a in json.loads(request.url.params["multi"])]
        return httpx.Response(200, json=[RECORDS[i] for i in asked if i in RECORDS])

    upstream.add("cache.obalkyknih.cz/api/books", books)
    upstream.add(
        "cache.obalkyknih.cz/file/toc/1/text",
        lambda r: httpx.Response(
            200,
            text="1. Pilot\n2. Ruža   a líška\n\n\n\n3. Púšť",
            headers={"content-type": "text/plain; charset=utf-8"},
        ),
    )
    upstream.add(
        "cache.obalkyknih.cz/file/cover",
        lambda r: httpx.Response(200, content=_jpeg(), headers={"content-type": "image/jpeg"}),
    )


def _add(admin: Client, library: str, isbn: str, title: str, **edition: Any) -> dict[str, Any]:
    r = admin.post(
        _url(library, "books"),
        json={
            "work": {"title": title, "description": edition.pop("work_description", None)},
            "edition": {"format": "print_book", "isbn": isbn, **edition},
        },
    )
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def test_lookup_and_add_carry_rating_annotation_and_toc(
    admin: Client, library: str, upstream: FakeUpstream
) -> None:
    _obalky(upstream)
    meta = admin.get(_url(library, f"metadata/isbn/{ISBN_A}")).json()
    assert meta["community_rating"] == 4.26
    assert meta["community_rating_count"] == 31
    assert meta["description"] == "Príbeh o malom princovi.\nPre deti aj dospelých."
    assert meta["toc_text"] == "1. Pilot\n2. Ruža a líška\n\n3. Púšť"
    assert meta["toc_url"] == "https://cache.obalkyknih.cz/file/toc/1/pdf?keywords="
    assert meta["links"] == [
        f"https://www.obalkyknih.cz/view?isbn={ISBN_A}",
        "https://www.databazeknih.cz/knihy/maly-princ-1",
        "https://www.cbdb.cz/kniha-1-maly-princ",
    ]

    added = _add(
        admin,
        library,
        ISBN_A,
        "Malý princ",
        community_rating=meta["community_rating"],
        community_rating_count=meta["community_rating_count"],
        community_rating_source="obalky_knih",
        toc_text=meta["toc_text"],
        toc_url=meta["toc_url"],
    )
    edition = admin.get(_url(library, f"editions/{added['edition_id']}")).json()
    assert edition["community_rating"] == 4.26
    assert edition["toc_text"].startswith("1. Pilot")

    # the table of contents is searchable
    hits = admin.get(_url(library, "browse"), params={"q": "líška"}).json()
    assert [w["id"] for w in hits["items"]] == [added["work_id"]]

    # a rating out of range or a link that is not http(s) is refused
    for bad in ({"community_rating": 7}, {"toc_url": "javascript:alert(1)"}):
        r = admin.patch(_url(library, f"editions/{added['edition_id']}"), json=bad)
        assert r.status_code == 422, bad


def test_fill_in_books_from_obalky_knih(
    admin: Client, library: str, upstream: FakeUpstream
) -> None:
    _obalky(upstream)
    a = _add(admin, library, ISBN_A, "Malý princ")
    b = _add(admin, library, ISBN_B, "Harry", work_description="Náš vlastný popis.")
    c = _add(admin, library, ISBN_C, "Neznáma kniha")
    no_isbn = admin.post(
        _url(library, "books"),
        json={"work": {"title": "Bez ISBN"}, "edition": {"format": "print_book"}},
    )
    assert no_isbn.status_code == 201

    status = admin.get(_url(library, "enrich/obalky-knih")).json()
    assert status == {"enabled": True, "editions": 3}

    # only the selected book
    r = admin.post(_url(library, "enrich/obalky-knih"), json={"work_ids": [b["work_id"]]})
    assert r.status_code == 200, r.text
    out = r.json()
    assert (out["checked"], out["found"], out["ratings"], out["covers"]) == (1, 1, 1, 1)
    assert out["descriptions"] == 0  # the book has its own description
    eb = admin.get(_url(library, f"editions/{b['edition_id']}")).json()
    assert eb["community_rating"] == 4.0  # 320 / 4 / 20
    assert eb["community_rating_count"] == 4
    assert eb["community_rating_source"] == "obalky_knih"
    assert eb["cover_id"]
    wb = admin.get(_url(library, f"works/{b['work_id']}")).json()
    assert wb["description"] == "Náš vlastný popis."
    assert wb["external_links"] == [f"https://www.obalkyknih.cz/view?isbn={ISBN_B}"]

    # the whole library, with progress
    r = admin.post(
        _url(library, "enrich/obalky-knih"),
        json={},
        headers={"accept": "text/event-stream"},
    )
    assert r.status_code == 200
    events = sse(r.text)
    assert events[-2][0] == "progress"
    assert events[-2][1] == {"done": 3, "total": 3}
    kind, result = events[-1]
    assert kind == "result"
    assert (result["checked"], result["found"]) == (3, 2)
    assert (result["ratings"], result["descriptions"], result["tocs"]) == (1, 1, 1)
    assert result["covers"] == 1  # book B has its cover already
    ea = admin.get(_url(library, f"editions/{a['edition_id']}")).json()
    assert ea["community_rating"] == 4.26
    assert ea["toc_text"].startswith("1. Pilot")
    assert ea["toc_url"].startswith("https://cache.obalkyknih.cz/file/toc/1/pdf")
    wa = admin.get(_url(library, f"works/{a['work_id']}")).json()
    assert wa["description"].startswith("Príbeh o malom princovi.")
    assert admin.get(_url(library, f"editions/{c['edition_id']}")).json()["cover_id"] is None

    # running again changes nothing that is already there
    again = admin.post(_url(library, "enrich/obalky-knih"), json={}).json()
    assert (again["updated"], again["group_id"]) == (0, None)

    # table: the readers' rating as a column and a sort key
    page = admin.get(
        _url(library, "browse"),
        params={"sort": "community_rating", "desc": "true", "details": "true"},
    ).json()
    titles = [w["title"] for w in page["items"]]
    assert titles[:2] == ["Malý princ", "Harry"]
    assert page["items"][0]["details"]["community_rating"] == 4.26
    assert page["items"][0]["details"]["community_rating_count"] == 31
    csv = admin.get(
        _url(library, "export/works.csv"),
        params=[("columns", "title"), ("columns", "community_rating"), ("delimiter", "semicolon")],
    ).text
    assert "Malý princ;4,26" in csv

    # one undoable operation
    assert admin.post(_url(library, f"history/{result['group_id']}/revert")).status_code == 200
    assert (
        admin.get(_url(library, f"editions/{a['edition_id']}")).json()["community_rating"] is None
    )


def test_fill_in_access_and_disabled(
    admin: Client,
    library: str,
    upstream: FakeUpstream,
    outsider: Client,
    client_factory: Callable[[], Client],
    app: Any,
) -> None:
    _obalky(upstream)
    _add(admin, library, ISBN_A, "Malý princ")
    viewer = invite_and_register(admin, client_factory(), library, "viewer", "v@example.org")
    for c, status in ((outsider, 404), (viewer, 403)):
        assert c.get(_url(library, "enrich/obalky-knih")).status_code == status
        assert c.post(_url(library, "enrich/obalky-knih"), json={}).status_code == status
        r = c.post(
            _url(library, "enrich/obalky-knih"),
            json={},
            headers={"accept": "text/event-stream"},
        )
        assert r.status_code == status
    # another library's books are not touched through a work id
    other = outsider.post("/api/v1/libraries", json={"name": "Cudzia"}).json()["id"]
    r = outsider.post(_url(other, "enrich/obalky-knih"), json={})
    assert r.json()["checked"] == 0

    state = app.state.polica
    state.metadata.providers = [
        p for p in state.metadata.providers if not isinstance(p, ObalkyKnih)
    ]
    assert admin.get(_url(library, "enrich/obalky-knih")).json()["enabled"] is False
    r = admin.post(_url(library, "enrich/obalky-knih"), json={})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "obalky_knih_disabled"


def _slovak(upstream: FakeUpstream, **extra: Any) -> None:
    """A Slovak book: its files are kept by the Slovak partner, CVTI SR."""
    record = _record(ISBN_A, 1, **extra) | {
        "cover_medium_url": "https://obalky.cvtisr.sk/file/cover/1/medium",
        "toc_pdf_url": "https://obalky.cvtisr.sk/file/toc/1/pdf",
    }
    upstream.json("cache.obalkyknih.cz/api/books", [record])
    upstream.add(
        "obalky.cvtisr.sk/file/cover",
        lambda r: httpx.Response(200, content=_jpeg(), headers={"content-type": "image/jpeg"}),
    )


def test_files_of_slovak_books_come_from_the_slovak_server(
    admin: Client, library: str, upstream: FakeUpstream
) -> None:
    _slovak(upstream, toc_full_text="1. Úvod\r\n2. Záver")
    work = _add(admin, library, ISBN_A, "Kniha")["work_id"]
    out = admin.post(_url(library, "enrich/obalky-knih"), json={"work_ids": [work]}).json()
    assert (out["found"], out["covers"], out["tocs"]) == (1, 1, 1)


def test_title_search_brings_text_and_rating_too(
    admin: Client, library: str, upstream: FakeUpstream
) -> None:
    _slovak(
        upstream,
        toc_full_text="1. Úvod\r\n2. Záver",
        annotation={"html": "<p>Anotácia.</p>"},
        rating_count=2,
        rating_sum=160,
    )
    ids = [{"type": "ISBN_13", "identifier": ISBN_A}]
    upstream.json(
        "www.googleapis.com/books/v1/volumes",
        {"items": [{"id": "g1", "volumeInfo": {"title": "Kniha", "industryIdentifiers": ids}}]},
    )
    [hit] = admin.get(_url(library, "metadata/search?q=kniha")).json()
    assert hit["cover_urls"][0].startswith("https://obalky.cvtisr.sk/file/cover/1/medium")
    assert (hit["description"], hit["toc_text"]) == ("Anotácia.", "1. Úvod\n2. Záver")
    assert (hit["community_rating"], hit["community_rating_count"]) == (4.0, 2)
    assert f"https://www.obalkyknih.cz/view?isbn={ISBN_A}" in hit["links"]


def test_missing_contents_do_not_cost_the_cover(
    admin: Client, library: str, upstream: FakeUpstream
) -> None:
    _slovak(upstream, toc_text_url="https://obalky.cvtisr.sk/file/toc/1/text")
    upstream.add("obalky.cvtisr.sk/file/toc", lambda r: httpx.Response(500))
    meta = admin.get(_url(library, f"metadata/isbn/{ISBN_A}")).json()
    assert meta["toc_text"] is None
    assert meta["cover_urls"][0].startswith("https://obalky.cvtisr.sk/")


def test_link_with_a_space_is_repaired(admin: Client, library: str, upstream: FakeUpstream) -> None:
    _slovak(
        upstream,
        ext_link={
            "cbdb": {"url": "https://www.cbdb.cz/kniha-1-a-popup book#1"},
            "long": {"url": "https://www.example.org/" + "x" * 990},
        },
    )
    work = _add(admin, library, ISBN_A, "Kniha")["work_id"]
    out = admin.post(_url(library, "enrich/obalky-knih"), json={}).json()
    assert (out["covers"], out["skipped"]) == (1, [])
    links = admin.get(_url(library, f"works/{work}")).json()["external_links"]
    assert links[1:] == ["https://www.cbdb.cz/kniha-1-a-popup%20book#1"]


def test_one_faulty_book_does_not_stop_the_others(
    admin: Client, library: str, upstream: FakeUpstream, monkeypatch: pytest.MonkeyPatch
) -> None:
    _obalky(upstream)
    bad = _add(admin, library, ISBN_A, "Chybná")["work_id"]
    good = _add(admin, library, ISBN_B, "Dobrá")["work_id"]
    records = ObalkyKnih.records

    def faulty(self: ObalkyKnih, isbns: list[str], *, toc: bool = False) -> Any:
        found = records(self, isbns, toc=toc)
        found[ISBN_A].community_rating = 99  # nothing the library accepts
        return found

    monkeypatch.setattr(ObalkyKnih, "records", faulty)
    out = admin.post(_url(library, "enrich/obalky-knih"), json={}).json()
    assert out["skipped"] == [{"work_id": bad, "title": "Chybná"}]
    assert admin.get(_url(library, f"works/{good}")).json()["external_links"]
    assert out["group_id"]
