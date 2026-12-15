"""Generic CSV import of books."""

import json
from collections.abc import Callable
from typing import Any

import pytest

from polica.services import books
from tests.conftest import Client, invite_and_register
from tests.test_browse import _post, _setup, _url

SAMPLE = (
    "Názov;Autor;Séria;Diel;ISBN;Vydavateľ;Rok vydania;Jazyk;Strany;Formát;Polica;Poznámka\n"
    "Kniha o lese;Mária Vzorová & Ján Príklad;Les;1;978-0-306-40615-7;Lipa;2019;"
    "slovenčina;120;;Biely regál / Tretia;darček\n"
    "Les v zime;Mária Vzorová;Les;2,5;;Lipa;2021;sk;96;e-kniha;;\n"
    ";Bez názvu;;;;;;;;;;\n"
    "Neznáma polica;Ján Príklad;;;;;1999;xx-invalid-lang;abc;;Pivnica;\n"
    "Zlé ISBN;Ján Príklad;;;123;;;;;;;\n"
)


def _files(text: str, encoding: str = "utf-8") -> dict[str, Any]:
    return {"file": ("kniznica.csv", text.encode(encoding), "text/csv")}


def _preview(c: Client, library: str, text: str, **options: Any) -> Any:
    return c.post(
        _url(library, "import/csv/preview"),
        files=_files(text),
        data={"options": json.dumps(options)},
    )


def _run(c: Client, library: str, text: str, dry_run: bool = False, **options: Any) -> Any:
    return c.post(
        _url(library, "import/csv"),
        files=_files(text),
        data={"options": json.dumps(options), "dry_run": "true" if dry_run else "false"},
    )


def sse(text: str) -> list[tuple[str, Any]]:
    """Events of a server-sent event stream: (name, data)."""
    out = []
    for block in text.split("\n\n"):
        fields = dict(
            line.split(": ", 1) for line in block.splitlines() if line and not line.startswith(":")
        )
        if "event" in fields:
            out.append((fields["event"], json.loads(fields["data"])))
    return out


def _stream(c: Client, library: str, text: str, dry_run: bool = False, **options: Any) -> Any:
    return c.post(
        _url(library, "import/csv"),
        files=_files(text),
        data={"options": json.dumps(options), "dry_run": "true" if dry_run else "false"},
        headers={"accept": "text/event-stream"},
    )


def _mapping(c: Client, library: str, text: str) -> dict[str, str]:
    r = _preview(c, library, text)
    assert r.status_code == 200, r.text
    return r.json()["suggested"]  # type: ignore[no-any-return]


def test_preview_sniffs_and_suggests(admin: Client, library: str) -> None:
    r = _preview(admin, library, SAMPLE)
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["delimiter"] == ";"
    assert p["encoding"] == "utf-8"
    assert p["total_rows"] == 5
    assert p["columns"][0] == "Názov"
    assert p["rows"][0][0] == "Kniha o lese"
    assert p["suggested"] == {
        "0": "title",
        "1": "authors",
        "2": "series",
        "3": "series_position",
        "4": "isbn",
        "5": "publisher",
        "6": "published_year",
        "7": "language",
        "8": "page_count",
        "9": "format",
        "10": "shelf",
        "11": "note",
    }
    # a Windows-1250 file (Slovak Excel) is recognized
    r = admin.post(
        _url(library, "import/csv/preview"),
        files={"file": ("a.csv", "Názov,Autor\nŽltá ľalia,Ľudo\n".encode("cp1250"), "text/csv")},
    )
    assert r.json()["encoding"] == "cp1250"
    assert r.json()["rows"] == [["Žltá ľalia", "Ľudo"]]
    assert r.json()["delimiter"] == ","


def test_dry_run_then_import(admin: Client, library: str) -> None:
    _setup(admin, library)
    mapping = _mapping(admin, library, SAMPLE)
    before = admin.get(_url(library, "browse")).json()["total"]

    check = _run(admin, library, SAMPLE, dry_run=True, mapping=mapping)
    assert check.status_code == 200, check.text
    c = check.json()
    assert c["dry_run"] is True
    assert c["group_id"] is None
    assert admin.get(_url(library, "browse")).json()["total"] == before

    r = _run(admin, library, SAMPLE, mapping=mapping)
    assert r.status_code == 200, r.text
    out = r.json()
    assert {k: out[k] for k in ("created", "duplicates", "unplaced", "error_count")} == {
        k: c[k] for k in ("created", "duplicates", "unplaced", "error_count")
    }
    assert out["created"] == 4
    assert out["unplaced"] == 1  # "Pivnica" is no shelf
    assert [(e["row"], e["code"]) for e in out["errors"]] == [(4, "no_title")]
    assert admin.get(_url(library, "browse")).json()["total"] == before + 4

    found = admin.get(_url(library, "browse"), params={"q": "kniha o lese"}).json()["items"]
    assert len(found) == 1
    work = found[0]
    assert work["authors"] == ["Mária Vzorová", "Ján Príklad"]
    detail = admin.get(_url(library, f"works/{work['id']}/detail")).json()
    edition = detail["editions"][0]
    assert edition["isbn13"] == "9780306406157"
    assert edition["language"] == "sk"
    assert edition["page_count"] == 120
    assert edition["published_year"] == 2019
    item = detail["items"][0]
    assert item["note"] == "darček"
    assert item["shelf_id"]

    winter = admin.get(_url(library, "browse"), params={"q": "les v zime"}).json()["items"][0]
    detail = admin.get(_url(library, f"works/{winter['id']}/detail")).json()
    assert detail["editions"][0]["format"] == "ebook"
    assert detail["items"][0]["kind"] == "digital"
    assert detail["work"]["series_position"] == 2.5
    # the series and the author were created once and reused
    assert len(admin.get(_url(library, "series")).json()["items"]) == 1
    names = [c["name"] for c in admin.get(_url(library, "creators")).json()["items"]]
    assert names.count("Mária Vzorová") == 1

    # bad values are dropped, not fatal
    odd = admin.get(_url(library, "browse"), params={"q": "neznama polica"}).json()["items"][0]
    detail = admin.get(_url(library, f"works/{odd['id']}/detail")).json()
    assert detail["editions"][0]["language"] is None
    assert detail["editions"][0]["page_count"] is None
    assert detail["items"][0]["shelf_id"] is None

    # the same file again: everything is a duplicate now
    again = _run(admin, library, SAMPLE, mapping=mapping).json()
    assert again["created"] == 0
    assert again["duplicates"] == 4

    # one operation that can be undone
    r = admin.post(_url(library, f"history/{out['group_id']}/revert"))
    assert r.status_code == 200, r.text
    assert admin.get(_url(library, "browse")).json()["total"] == before


def test_import_streams_progress(
    admin: Client, library: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _setup(admin, library)
    mapping = _mapping(admin, library, SAMPLE)
    before = admin.get(_url(library, "browse")).json()["total"]

    check = _stream(admin, library, SAMPLE, dry_run=True, mapping=mapping)
    assert check.status_code == 200, check.text
    assert check.headers["content-type"].startswith("text/event-stream")
    events = sse(check.text)
    assert events[-1][0] == "result"
    assert events[-1][1]["dry_run"] is True
    assert events[-2] == ("progress", {"done": 5, "total": 5})
    assert admin.get(_url(library, "browse")).json()["total"] == before

    r = _stream(admin, library, SAMPLE, mapping=mapping)
    kind, out = sse(r.text)[-1]
    assert kind == "result"
    assert out["created"] == 4
    assert admin.get(_url(library, "browse")).json()["total"] == before + 4
    # still one operation that can be undone
    r = admin.post(_url(library, f"history/{out['group_id']}/revert"))
    assert r.status_code == 200, r.text
    assert admin.get(_url(library, "browse")).json()["total"] == before

    # a failure inside the import arrives as an error event, and nothing is saved
    r = _stream(admin, library, SAMPLE, mapping={"1": "authors"})
    assert r.status_code == 422  # checked before the stream starts
    calls = 0
    add_book = books.add_book

    def failing(*args: Any, **kwargs: Any) -> Any:
        nonlocal calls
        calls += 1
        if calls > 2:
            raise RuntimeError("disk on fire")
        return add_book(*args, **kwargs)

    monkeypatch.setattr(books, "add_book", failing)
    kind, error = sse(_stream(admin, library, SAMPLE, mapping=mapping).text)[-1]
    assert kind == "error"
    assert error["error"]["code"] == "internal_error"
    assert admin.get(_url(library, "browse")).json()["total"] == before


def test_duplicates_against_existing(admin: Client, library: str) -> None:
    _setup(admin, library)  # has "Malý princ" with ISBN 9788055604107
    text = "Title,Author,ISBN\nMalý princ,Antoine de Saint-Exupéry,\nIný,X,9788055604107\nNová,Y,\n"
    mapping = {"0": "title", "1": "authors", "2": "isbn"}
    out = _run(admin, library, text, mapping=mapping).json()
    assert out["duplicates"] == 2
    assert out["created"] == 1
    out = _run(admin, library, text, mapping=mapping, duplicates="import").json()
    assert out["created"] == 3


def test_without_copies_and_default_format(admin: Client, library: str) -> None:
    text = "title\nAudio príbeh\n"
    out = _run(
        admin,
        library,
        text,
        mapping={"0": "title"},
        create_items=False,
        default_format="audiobook",
    ).json()
    assert out["created"] == 1
    work = admin.get(_url(library, "browse")).json()["items"][0]
    detail = admin.get(_url(library, f"works/{work['id']}/detail")).json()
    assert detail["items"] == []
    assert detail["editions"][0]["format"] == "audiobook"


def test_bad_input(admin: Client, library: str) -> None:
    assert _run(admin, library, SAMPLE, mapping={"1": "authors"}).json()["error"]["code"] == (
        "csv_no_title"
    )
    assert _preview(admin, library, "").json()["error"]["code"] == "csv_invalid"
    r = admin.post(
        _url(library, "import/csv/preview"),
        files={"file": ("a.png", b"\x89PNG\x00\x00\x00", "image/png")},
    )
    assert r.json()["error"]["code"] == "csv_invalid"
    r = admin.post(
        _url(library, "import/csv/preview"),
        files=_files("a\n1\n"),
        data={"options": json.dumps({"mapping": {"0": "password"}})},
    )
    assert r.status_code == 422
    # a mapping to a column that does not exist is harmless
    out = _run(admin, library, "title\nKniha\n", mapping={"0": "title", "7": "isbn"}).json()
    assert out["created"] == 1


def test_access(
    admin: Client, library: str, outsider: Client, client_factory: Callable[[], Client]
) -> None:
    viewer = invite_and_register(admin, client_factory(), library, "viewer", "v@example.org")
    text = "title\nKniha\n"
    for c, status in ((outsider, 404), (viewer, 403)):
        assert _preview(c, library, text).status_code == status
        assert _run(c, library, text, mapping={"0": "title"}).status_code == status
        assert _stream(c, library, text, mapping={"0": "title"}).status_code == status
    _post(admin, library, "rooms", {"name": "Obývačka"})
