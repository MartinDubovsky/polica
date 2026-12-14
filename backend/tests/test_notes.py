"""Notes, quotes and highlights: writing, search, tags, export, personal notes,
photos of pages with OCR, MCP and access control."""

import io
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from polica import ocr
from tests.conftest import Client, invite_and_register
from tests.test_browse import _post, _setup, _url
from tests.test_mcp import ToolFailed, connect

LINE_1 = "Kniha je najlepší priateľ"
LINE_2 = "človeka na celý život."
# A font with Slovak letters; Pillow's built-in font has none.
FONT = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")


def _page_image() -> bytes:
    """A "page": two lines of text in the middle, a grey stripe at the top."""
    img = Image.new("RGB", (1200, 900), "white")
    draw = ImageDraw.Draw(img)
    draw.rectangle((0, 0, 1200, 120), fill=(160, 160, 160))
    font = ImageFont.truetype(str(FONT), 56) if FONT.is_file() else ImageFont.load_default(size=56)
    draw.text((80, 380), LINE_1, fill="black", font=font)
    draw.text((80, 470), LINE_2, fill="black", font=font)
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def _upload_page(c: Client, library: str) -> Any:
    return c.post(
        _url(library, "media") + "?kind=page",
        files={"file": ("strana.png", _page_image(), "image/png")},
    )


def _note(c: Client, library: str, **data: Any) -> Any:
    return c.post(_url(library, "notes"), json=data)


def _overview(c: Client, library: str, query: str = "") -> dict[str, Any]:
    r = c.get(_url(library, "notes/overview") + query)
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


def test_tidy_joins_lines_and_split_words() -> None:
    raw = "Kniha je naj-\nlepší priateľ\nčloveka.\n\nDruhý  odsek.\f"
    assert ocr.tidy(raw) == "Kniha je najlepší priateľ človeka.\n\nDruhý odsek."
    # a blank line inside a sentence is noise; one after a sentence is a paragraph
    assert ocr.tidy("lebo nikdy\n\nneodbieha.\n\nnový") == "lebo nikdy neodbieha.\n\nnový"


def test_notes_write_search_tags_export(admin: Client, library: str) -> None:
    data = _setup(admin, library)
    prince, tale = data["prince"], data["tale"]
    person = _post(admin, library, "people", {"kind": "household", "name": "Hana"})
    edition = admin.get(_url(library, f"works/{prince['id']}/detail")).json()["editions"][0]

    quote = _note(
        admin,
        library,
        work_id=prince["id"],
        edition_id=edition["id"],
        person_id=person["id"],
        kind="quote",
        text="Správne vidíme len srdcom.",
        page=" 72 ",
        tags=["Láska", "Láska", "priateľstvo"],
    )
    assert quote.status_code == 201, quote.text
    quote = quote.json()
    assert quote["page"] == "72"
    assert quote["tags"] == ["Láska", "priateľstvo"]  # duplicates dropped
    assert quote["personal"] is False
    assert quote["attachments"] == []
    note = _note(admin, library, work_id=tale["id"], text="Prečítať deťom znova.").json()
    assert note["kind"] == "note"

    # nothing to save, or an edition of another work
    assert _note(admin, library, work_id=tale["id"], text="  ").status_code == 422
    r = _note(admin, library, work_id=tale["id"], edition_id=edition["id"], text="x")
    assert r.status_code == 422

    # search ignores case and diacritics, also in tags; filters combine
    assert [i["note"]["id"] for i in _overview(admin, library, "?q=SRDCOM")["items"]] == [
        quote["id"]
    ]
    assert _overview(admin, library, "?q=laska")["total"] == 1
    assert _overview(admin, library, "?q=srdcom%20deti")["total"] == 0
    assert _overview(admin, library, "?q=100%25")["total"] == 0  # LIKE wildcards are text
    assert _overview(admin, library, "?kind=quote")["total"] == 1
    assert _overview(admin, library, "?kind=quote&kind=note")["total"] == 2
    assert _overview(admin, library, f"?person_id={person['id']}")["total"] == 1
    assert _overview(admin, library, "?tag=priateľstvo")["total"] == 1
    page = _overview(admin, library)
    assert [i["work"]["title"] for i in page["items"]] == ["Žltá rozprávka", "Malý princ"]
    assert admin.get(_url(library, "notes/tags")).json() == [
        {"tag": "Láska", "count": 1},
        {"tag": "priateľstvo", "count": 1},
    ]

    # the book page shows the notes
    detail = admin.get(_url(library, f"works/{prince['id']}/detail")).json()
    assert [n["id"] for n in detail["notes"]] == [quote["id"]]

    # Markdown export, translated
    r = admin.get(_url(library, "notes/export.md") + "?lang=sk")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/markdown")
    md = r.text
    assert md.startswith("# Poznámky\n")
    assert "## Malý princ\n\n> Správne vidíme len srdcom.\n\n*Citát · s. 72 · #Láska" in md
    assert md.index("## Malý princ") < md.index("## Žltá rozprávka")
    assert "# Notes" in admin.get(_url(library, "notes/export.md") + "?lang=en").text

    # editing keeps the search up to date; undo works through history
    r = admin.patch(
        _url(library, f"notes/{note['id']}"),
        json={"version": note["version"], "text": "Prečítať vnúčatám."},
    )
    assert r.status_code == 200, r.text
    assert _overview(admin, library, "?q=vnucatam")["total"] == 1
    group = admin.get(_url(library, "history")).json()[0]["group_id"]
    assert admin.post(_url(library, f"history/{group}/revert")).status_code == 200
    assert _overview(admin, library, "?q=vnucatam")["total"] == 0

    # a person named on notes cannot be deleted; a work takes its notes to the trash
    r = admin.delete(_url(library, f"people/{person['id']}"))
    assert r.status_code == 409
    assert r.json()["error"]["details"]["used_by"]["note"] == 1
    r = admin.delete(_url(library, f"works/{prince['id']}") + "?cascade=true")
    assert r.status_code == 204, r.text
    assert _overview(admin, library)["total"] == 1
    trashed = admin.get(_url(library, "notes") + "?deleted=true").json()["items"]
    assert [n["id"] for n in trashed] == [quote["id"]]


def test_personal_notes_and_roles(admin: Client, library: str, client_factory: Any) -> None:
    data = _setup(admin, library)
    work = data["prince"]["id"]
    viewer = invite_and_register(admin, client_factory(), library, "viewer", "v@example.org")
    editor = invite_and_register(admin, client_factory(), library, "editor", "e@example.org")

    # a viewer keeps personal notes, but cannot write shared ones
    mine = _note(viewer, library, work_id=work, text="Moja tajná myšlienka.", personal=True)
    assert mine.status_code == 201, mine.text
    mine = mine.json()
    assert _note(viewer, library, work_id=work, text="Pre všetkých.").status_code == 403
    shared = _note(editor, library, work_id=work, text="Pre všetkých.").json()

    # nobody else sees a personal note, not even the owner of the library
    assert _overview(viewer, library)["total"] == 2
    assert _overview(admin, library)["total"] == 1
    assert _overview(admin, library, "?q=tajna")["total"] == 0
    assert admin.get(_url(library, f"notes/{mine['id']}")).status_code == 404
    assert admin.delete(_url(library, f"notes/{mine['id']}")).status_code == 404
    assert _overview(viewer, library, "?personal=true")["total"] == 1
    assert "tajná" not in admin.get(_url(library, "notes/export.md")).text
    detail = admin.get(_url(library, f"works/{work}/detail")).json()
    assert [n["id"] for n in detail["notes"]] == [shared["id"]]
    history = admin.get(_url(library, "history") + "?entity_type=note").json()
    assert {h["entity_id"] for h in history} == {shared["id"]}

    # the viewer cannot make a personal note shared, nor edit shared ones
    r = viewer.patch(
        _url(library, f"notes/{mine['id']}"), json={"version": mine["version"], "personal": False}
    )
    assert r.status_code == 403
    r = viewer.patch(
        _url(library, f"notes/{shared['id']}"), json={"version": shared["version"], "text": "x"}
    )
    assert r.status_code == 403


def test_page_photos_and_ocr(
    admin: Client, library: str, client_factory: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = _setup(admin, library)
    work = data["prince"]["id"]
    viewer = invite_and_register(admin, client_factory(), library, "viewer", "v@example.org")

    # every member may upload a photo of a page (for personal notes), not covers
    page = _upload_page(viewer, library)
    assert page.status_code == 201, page.text
    page = page.json()
    assert page["kind"] == "page"
    r = viewer.post(
        _url(library, "media") + "?kind=cover",
        files={"file": ("x.png", _page_image(), "image/png")},
    )
    assert r.status_code == 403

    crop = [0.05, 0.38, 0.9, 0.24]
    r = _note(
        viewer,
        library,
        work_id=work,
        kind="quote",
        personal=True,
        attachments=[{"media_id": page["id"], "crop": crop}],
    )
    assert r.status_code == 201, r.text  # a photo alone is enough
    assert r.json()["attachments"] == [{"media_id": page["id"], "crop": crop}]
    for bad in ([0.5, 0.5, 0.6, 0.2], [0, 0, 0, 0.5], [0, 0, 0.5]):
        r = _note(viewer, library, work_id=work, personal=True,
                  attachments=[{"media_id": page["id"], "crop": bad}])  # fmt: skip
        assert r.status_code == 422, bad
    cover = admin.post(
        _url(library, "media") + "?kind=cover",
        files={"file": ("x.png", _page_image(), "image/png")},
    ).json()
    r = _note(admin, library, work_id=work, text="x", attachments=[{"media_id": cover["id"]}])
    assert r.status_code == 422  # only photos of pages

    # without Tesseract the server says so
    monkeypatch.setattr(ocr, "installed_languages", lambda: frozenset())
    r = viewer.post(_url(library, "ocr"), json={"media_id": page["id"], "crop": crop})
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "ocr_unavailable"
    assert viewer.get(_url(library, "ocr")).json() == {"languages": []}
    monkeypatch.undo()

    r = viewer.post(_url(library, "ocr"), json={"media_id": page["id"], "crop": [0, 0, 0.004, 0.5]})
    assert r.status_code == 422
    other = admin.post(
        _url(library, "media") + "?kind=photo",
        files={"file": ("x.png", _page_image(), "image/png")},
    ).json()
    r = viewer.post(_url(library, "ocr"), json={"media_id": other["id"]})
    assert r.status_code == 404  # pages and covers only

    if "sk" not in ocr.installed_languages() or not FONT.is_file():
        pytest.skip("Tesseract with Slovak or the DejaVu font is not installed")
    assert "sk" in viewer.get(_url(library, "ocr")).json()["languages"]
    r = viewer.post(
        _url(library, "ocr"), json={"media_id": page["id"], "crop": crop, "languages": ["sk"]}
    )
    assert r.status_code == 200, r.text
    text = r.json()["text"]
    assert "najlepší priateľ" in text
    assert "človeka" in text
    assert "\n" not in text  # the two lines are one paragraph
    # a photographed cover is read the same way (adding a book by its cover)
    r = admin.post(_url(library, "ocr"), json={"media_id": cover["id"], "languages": ["sk"]})
    assert r.status_code == 200, r.text
    assert "človeka" in r.json()["text"]


def test_notes_access(admin: Client, library: str, outsider: Client) -> None:
    data = _setup(admin, library)
    work = data["prince"]["id"]
    page = _upload_page(admin, library).json()
    note = _note(
        admin, library, work_id=work, text="Tajné", attachments=[{"media_id": page["id"]}]
    ).json()

    # another library's member reaches nothing
    for url in (
        "notes/overview",
        "notes/tags",
        "notes/export.md",
        f"notes/{note['id']}",
        "ocr",
        f"media/{page['id']}",
    ):
        assert outsider.get(_url(library, url)).status_code in (403, 404), url
    assert _note(outsider, library, work_id=work, text="x").status_code in (403, 404)
    r = outsider.post(_url(library, "ocr"), json={"media_id": page["id"]})
    assert r.status_code in (403, 404)
    assert _upload_page(outsider, library).status_code in (403, 404)

    # nor can it use this library's work, photo or note from its own library
    own = outsider.get("/api/v1/libraries").json()[0]["id"]
    own_work = _post(outsider, own, "works", {"title": "Moja kniha"})
    assert _note(outsider, own, work_id=work, text="x").status_code == 422
    r = _note(
        outsider, own, work_id=own_work["id"], text="x", attachments=[{"media_id": page["id"]}]
    )
    assert r.status_code == 422
    assert outsider.post(_url(own, "ocr"), json={"media_id": page["id"]}).status_code == 404
    assert outsider.get(_url(own, f"notes/{note['id']}")).status_code == 404
    assert _overview(outsider, own)["total"] == 0


def test_mcp_notes(http: TestClient, admin: Client, library: str) -> None:
    data = _setup(admin, library)
    work = data["prince"]["id"]
    _note(admin, library, work_id=work, kind="quote", text="Správne vidíme len srdcom.")
    _note(admin, library, work_id=work, text="Moje", personal=True)

    mcp = connect(http, admin, library)
    found = mcp.call("list_notes", query="srdcom")
    assert found["total"] == 1
    assert found["notes"][0]["work_title"] == "Malý princ"
    assert mcp.call("list_notes")["total"] == 2  # the user's own personal note too
    assert len(mcp.call("get_work", work_id=work)["notes"]) == 2

    out = mcp.call(
        "propose_changes",
        title="Prepis strany",
        changes=[
            {
                "op": "create",
                "entity": "note",
                "data": {
                    "work_id": work,
                    "kind": "quote",
                    "text": "Bol to len líšky.",
                    "page": "70",
                },
                "reason": "Prepis odfotenej strany",
                "confidence": 0.8,
            }
        ],
    )
    assert out["status"] == "waiting_for_approval"
    assert admin.get(_url(library, "notes/overview") + "?q=lisky").json()["total"] == 0
    detail = admin.get(_url(library, f"change-sets/{out['change_set_id']}")).json()
    assert detail["changes"][0]["label"] == "Malý princ"
    ids = [c["id"] for c in detail["changes"]]
    assert (
        admin.post(_url(library, "proposals/approve"), json={"change_ids": ids}).status_code == 200
    )
    assert admin.get(_url(library, "notes/overview") + "?q=lisky").json()["total"] == 1

    with pytest.raises(ToolFailed, match="personal"):
        mcp.call(
            "propose_changes",
            title="x",
            changes=[
                {
                    "op": "create",
                    "entity": "note",
                    "data": {"work_id": work, "text": "x", "personal": True},
                }
            ],
        )
