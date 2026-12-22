"""Reading in the app: the place in a file, bookmarks, highlights, readings."""

from typing import Any

import pytest

from polica.filejobs import FileWorker
from tests import bookfiles as bf
from tests.conftest import Client, invite_and_register
from tests.test_browse import _post, _url
from tests.test_files import _detail, upload, worker  # noqa: F401

CFI = "epubcfi(/6/4!/4/2,/1:0,/1:5)"


def _place(
    c: Client, library: str, file: str, locator: str, fraction: float = 0.0, **x: Any
) -> Any:
    r = c.put(
        _url(library, f"files/{file}/position"),
        json={"locator": locator, "fraction": fraction, **x},
    )
    assert r.status_code == 200, r.text
    return r.json()


def _open(c: Client, library: str, file: str) -> Any:
    r = c.get(_url(library, f"files/{file}/open"))
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def ebook(admin: Client, library: str, worker: FileWorker) -> dict[str, Any]:  # noqa: F811
    done = upload(admin, worker, library, [("a.epub", bf.epub())])
    return _detail(admin, library, done["work"]["id"])


def test_place_and_reading(admin: Client, library: str, ebook: dict[str, Any]) -> None:
    file = ebook["files"][0]["id"]
    work = ebook["work"]["id"]
    before = _open(admin, library, file)
    assert (before["position"], before["reading"], before["bookmarks"]) == (None, None, [])
    assert before["work"]["title"] == ebook["work"]["title"]
    # just opening a book is not reading it
    assert _place(admin, library, file, CFI, 0.2)["recorded"] is None
    assert _place(admin, library, file, CFI, 0.205)["recorded"] is None
    assert _detail(admin, library, work)["readings"] == []
    reading = _place(admin, library, file, CFI, 0.25)["recorded"]
    assert (reading["status"], reading["progress_percent"]) == ("reading", 25)
    assert reading["item_id"] == ebook["items"][0]["id"]
    assert reading["participants"][0]["role"] == "reader"

    # further progress is not an edit: the version stays, so an open form can be saved
    assert _place(admin, library, file, CFI, 0.5)["recorded"] is None
    (row,) = _detail(admin, library, work)["readings"]
    assert (row["progress_percent"], row["version"]) == (50, reading["version"])
    history = admin.get(_url(library, "history")).json()
    rows = history["entries"] if isinstance(history, dict) else history
    assert len([h for h in rows if h["entity_type"] == "reading"]) == 1

    opened = _open(admin, library, file)
    assert (opened["position"]["locator"], opened["position"]["fraction"]) == (CFI, 0.5)
    assert opened["reading"]["id"] == row["id"]
    assert _detail(admin, library, work)["positions"][0]["fraction"] == 0.5
    (current,) = admin.get(_url(library, "in-progress")).json()
    assert (current["work"]["id"], current["file_id"], current["fraction"]) == (work, file, 0.5)

    # a finished book leaves the list and reading it again records nothing by itself
    r = admin.patch(
        _url(library, f"readings/{row['id']}"),
        json={"version": row["version"], "status": "finished", "finished_on": "2030-01-01"},
    )
    assert r.status_code == 200, r.text
    assert admin.get(_url(library, "in-progress")).json() == []
    assert _place(admin, library, file, CFI, 0.8)["recorded"] is None
    assert _open(admin, library, file)["read_before"] is True
    assert len(_detail(admin, library, work)["readings"]) == 1


def test_a_discarded_reading_is_not_recorded_again(
    admin: Client, library: str, ebook: dict[str, Any]
) -> None:
    file = ebook["files"][0]["id"]
    _place(admin, library, file, CFI, 0.0)
    reading = _place(admin, library, file, CFI, 0.1)["recorded"]
    assert admin.delete(_url(library, f"readings/{reading['id']}")).status_code in (200, 204)
    assert _place(admin, library, file, CFI, 0.2)["recorded"] is None
    assert _open(admin, library, file)["reading"] is None


def test_pdf_page_shows_in_the_reading(admin: Client, library: str, worker: FileWorker) -> None:  # noqa: F811
    done = upload(admin, worker, library, [("a.pdf", bf.pdf(title="Mapa", author="Eva Lesná"))])
    if done["status"] == "review":
        r = admin.post(_url(library, f"file-imports/{done['id']}/accept"), json={"title": "Mapa"})
        assert r.status_code == 200, r.text
        done = r.json()
    file = _detail(admin, library, done["work"]["id"])["files"][0]["id"]
    _place(admin, library, file, "page:1", 0.0)
    assert _place(admin, library, file, "page:7", 0.3)["recorded"]["progress_page"] == 7
    (row,) = _detail(admin, library, done["work"]["id"])["readings"]
    assert row["progress_page"] == 7


def test_audiobook_in_parts_has_one_place(
    admin: Client,
    library: str,
    worker: FileWorker,  # noqa: F811
) -> None:
    tags = {"TALB": "Hvezdár z prístavu", "TPE1": "Eva Lesná"}
    files = [
        ("01.mp3", bf.mp3(10, TIT2="Jedna", TRCK="1", **tags)),
        ("02.mp3", bf.mp3(30, TIT2="Dve", TRCK="2", **tags)),
    ]
    done = upload(admin, worker, library, files)
    if done["status"] == "review":
        r = admin.post(_url(library, f"file-imports/{done['id']}/accept"), json={"title": "H"})
        assert r.status_code == 200, r.text
        done = r.json()
    d = _detail(admin, library, done["work"]["id"])
    first, second = (f["id"] for f in d["files"])
    assert _place(admin, library, first, "0", 0.9)["fraction"] == 0  # computed, not taken
    saved = _place(admin, library, second, "10.5", speed=1.25)
    assert saved["fraction"] == pytest.approx(0.51, abs=0.02)
    assert saved["recorded"]["participants"][0]["role"] == "listener"
    for file in (first, second):
        o = _open(admin, library, file)
        assert [p["id"] for p in o["parts"]] == [first, second]
        assert (o["position"]["file_id"], o["position"]["speed"]) == (second, 1.25)
    assert len(admin.get(_url(library, "in-progress")).json()) == 1
    for bad in ("nan", "-1", "inf", CFI):
        r = admin.put(_url(library, f"files/{first}/position"), json={"locator": bad})
        assert r.status_code == 422, bad


def test_bookmarks(admin: Client, library: str, ebook: dict[str, Any]) -> None:
    file = ebook["files"][0]["id"]
    body = {"locator": CFI, "fraction": 0.4, "label": "Kapitola 2"}
    r = admin.post(_url(library, f"files/{file}/bookmarks"), json=body)
    assert r.status_code == 201, r.text
    again = admin.post(_url(library, f"files/{file}/bookmarks"), json=body)
    assert again.json()["id"] == r.json()["id"]
    assert [b["label"] for b in _open(admin, library, file)["bookmarks"]] == ["Kapitola 2"]
    assert admin.delete(_url(library, f"bookmarks/{r.json()['id']}")).status_code == 204
    assert _open(admin, library, file)["bookmarks"] == []


def test_highlights_are_notes(admin: Client, library: str, ebook: dict[str, Any]) -> None:
    file = ebook["files"][0]["id"]
    anchor = {"file_id": file, "locator": CFI, "fraction": 0.4, "color": "blue"}
    note = {
        "work_id": ebook["work"]["id"],
        "kind": "highlight",
        "text": "Svetlo nad prístavom",
        "comment": "Sem sa vrátiť",
        "anchor": anchor,
        "personal": True,
    }
    made = _post(admin, library, "notes", note)
    assert (made["anchor"], made["comment"]) == (anchor, "Sem sa vrátiť")
    _post(admin, library, "notes", {"work_id": ebook["work"]["id"], "text": "Iná"})
    assert [n["id"] for n in _open(admin, library, file)["highlights"]] == [made["id"]]
    found = admin.get(_url(library, "notes/overview"), params={"q": "vratit"}).json()
    assert found["total"] == 1
    assert "Sem sa vrátiť" in admin.get(_url(library, "notes/export.md")).text
    # the place must be in a file of the same book
    other = _post(admin, library, "works", {"title": "Iná kniha"})
    r = admin.post(_url(library, "notes"), json={**note, "work_id": other["id"]})
    assert r.status_code == 422


def test_places_are_personal(
    admin: Client, library: str, ebook: dict[str, Any], client_factory: Any
) -> None:
    file = ebook["files"][0]["id"]
    work = ebook["work"]["id"]
    viewer = invite_and_register(admin, client_factory(), library, "viewer", "v@example.org")
    _place(admin, library, file, CFI, 0.3)
    mark = admin.post(_url(library, f"files/{file}/bookmarks"), json={"locator": CFI}).json()["id"]
    opened = _open(viewer, library, file)
    assert (opened["position"], opened["bookmarks"]) == (None, [])
    assert viewer.get(_url(library, f"files/{file}/position")).json() is None
    assert viewer.get(_url(library, "in-progress")).json() == []
    assert viewer.delete(_url(library, f"bookmarks/{mark}")).status_code == 404
    # a viewer may read, but records of the household stay as they are
    _place(viewer, library, file, CFI, 0.1)
    assert _place(viewer, library, file, CFI, 0.6)["recorded"] is None
    assert _detail(admin, library, work)["readings"] == []
    assert _open(admin, library, file)["position"]["fraction"] == 0.3


def test_other_libraries_cannot_reach_places(
    admin: Client, library: str, ebook: dict[str, Any], outsider: Client
) -> None:
    other = next(x["id"] for x in admin.get("/api/v1/libraries").json() if x["name"] == "Iná")
    file = ebook["files"][0]["id"]
    mark = admin.post(_url(library, f"files/{file}/bookmarks"), json={"locator": CFI}).json()["id"]
    for lib in (library, other):
        base = _url(lib, f"files/{file}")
        assert outsider.get(f"{base}/open").status_code == 404
        assert outsider.get(f"{base}/position").status_code == 404
        assert outsider.put(f"{base}/position", json={"locator": CFI}).status_code == 404
        assert outsider.post(f"{base}/bookmarks", json={"locator": CFI}).status_code == 404
        assert outsider.delete(_url(lib, f"bookmarks/{mark}")).status_code == 404
    assert outsider.get(_url(library, "in-progress")).status_code == 404
    # nor may a note point into a file of another library
    work = _post(outsider, other, "works", {"title": "Iná"})
    anchor = {"file_id": file, "locator": CFI}
    body = {"work_id": work["id"], "text": "x", "anchor": anchor}
    assert outsider.post(_url(other, "notes"), json=body).status_code == 422


def test_places_travel_with_the_export(admin: Client, library: str, ebook: dict[str, Any]) -> None:
    file = ebook["files"][0]["id"]
    _place(admin, library, file, CFI, 0.3)
    body = {"locator": CFI, "fraction": 0.3, "label": "Tu"}
    admin.post(_url(library, f"files/{file}/bookmarks"), json=body)
    anchor = {"file_id": file, "locator": CFI, "fraction": 0.3}
    note = {"work_id": ebook["work"]["id"], "kind": "highlight", "text": "x", "anchor": anchor}
    _post(admin, library, "notes", note)
    for query, whole in (("", False), ("?files=true", True)):
        content = admin.get(_url(library, f"export/library.zip{query}")).content
        r = admin.post(
            "/api/v1/libraries/import",
            files={"file": ("e.zip", content)},
            data={"name": f"Kópia {whole}"},
        )
        assert r.status_code == 201, r.text
        copy = r.json()["library_id"]
        work = admin.get(_url(copy, "browse")).json()["items"][0]["id"]
        d = _detail(admin, copy, work)
        assert len(d["notes"]) == 1
        if not whole:
            assert d["notes"][0]["anchor"] is None
            continue
        new = d["files"][0]["id"]
        assert d["notes"][0]["anchor"]["file_id"] == new != file
        o = _open(admin, copy, new)
        assert o["position"]["fraction"] == 0.3
        assert [b["label"] for b in o["bookmarks"]] == ["Tu"]
        assert len(o["highlights"]) == 1
