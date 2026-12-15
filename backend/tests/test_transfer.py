"""Full export of a library and import as a new library."""

import io
import json
import zipfile
from collections.abc import Callable
from typing import Any

from polica.config import Settings
from tests.conftest import Client, invite_and_register
from tests.test_browse import _post, _setup, _url
from tests.test_catalog import _jpeg
from tests.test_csv_import import sse
from tests.test_photos import _upload
from tests.test_reading import _item, _people


def _rich_library(c: Client, library: str) -> dict[str, Any]:
    data = _setup(c, library)
    p = _people(c, library)
    prince = data["prince"]["id"]
    # a cover on the edition of "Malý princ"
    cover = c.post(_url(library, "media") + "?kind=cover", files={"file": ("c.jpg", _jpeg())})
    assert cover.status_code == 201, cover.text
    edition = c.get(_url(library, f"works/{prince}/detail")).json()["editions"][0]
    r = c.patch(
        _url(library, f"editions/{edition['id']}"),
        json={"cover_id": cover.json()["id"], "version": edition["version"]},
    )
    assert r.status_code == 200, r.text
    series = _post(c, library, "series", {"name": "Rozprávky"})
    tale = data["tale"]
    r = c.patch(
        _url(library, f"works/{tale['id']}"),
        json={"series_id": series["id"], "series_position": 2, "version": tale["version"]},
    )
    assert r.status_code == 200, r.text
    _post(
        c,
        library,
        "readings",
        {
            "work_id": prince,
            "participants": [{"person_id": p["eva"]["id"]}, {"person_id": p["kubko"]["id"]}],
            "status": "finished",
            "finished_on": "2024-06-01",
            "rating": 5,
        },
    )
    item = _item(c, library, prince)
    _post(
        c,
        library,
        "loans",
        {
            "item_id": item["id"],
            "direction": "out",
            "person_id": p["fero"]["id"],
            "lent_on": "2026-12-01",
            "due_on": "2027-01-15",
        },
    )
    _post(c, library, "lists", {"name": "Na leto", "work_ids": [prince, tale["id"]]})
    flt = {"op": "and", "items": [{"field": "format", "values": ["ebook"]}]}
    _post(c, library, "views", {"name": "Exupéry", "filter": flt, "personal": True})
    _post(c, library, "notes", {"work_id": prince, "kind": "quote", "text": "Čo je dôležité…"})
    _post(c, library, "notes", {"work_id": prince, "text": "Moja poznámka", "personal": True})
    _post(
        c,
        library,
        "wishes",
        {"work_id": data["night"]["id"], "kind": "buy", "person_id": p["eva"]["id"]},
    )
    photo = _upload(c, library, data["shelf"]["bookcase_id"])
    assert photo.status_code == 201, photo.text
    return data


def _export(c: Client, library: str) -> bytes:
    r = c.get(_url(library, "export/library.zip"))
    assert r.status_code == 200, r.text
    assert r.headers["content-type"] == "application/zip"
    return r.content


def _import(c: Client, archive: bytes, name: str | None = None) -> Any:
    return c.post(
        "/api/v1/libraries/import",
        files={"file": ("export.zip", archive, "application/zip")},
        data={"name": name} if name else {},
    )


def test_export_contents(admin: Client, library: str) -> None:
    _rich_library(admin, library)
    archive = zipfile.ZipFile(io.BytesIO(_export(admin, library)))
    names = set(archive.namelist())
    manifest = json.loads(archive.read("manifest.json"))
    assert manifest["format"] == "polica-library"
    assert manifest["library"]["name"] == "Domáca knižnica"
    assert manifest["counts"]["work"] == 3
    assert manifest["counts"]["note"] == 2
    assert {"data/work.json", "csv/work.csv", "data/media.json"} <= names
    media = json.loads(archive.read("data/media.json"))
    assert sorted(m["kind"] for m in media) == ["cover", "shelf"]
    assert all(f"media/{m['id']}.webp" in names for m in media)
    people = json.loads(archive.read("data/person.json"))
    assert [p["name"] for p in people if p.get("exporter")] == ["Admin"]
    assert archive.read("csv/work.csv").startswith("﻿".encode())


def test_round_trip(admin: Client, library: str) -> None:
    _rich_library(admin, library)
    r = _import(admin, _export(admin, library), name="Kópia")
    assert r.status_code == 201, r.text
    out = r.json()
    assert out["skipped_count"] == 0, out["skipped"]
    assert out["skipped_media"] == 0
    assert out["counts"]["work"] == 3
    copy = out["library_id"]
    assert out["name"] == "Kópia"

    page = admin.get(_url(copy, "browse")).json()
    assert sorted(w["title"] for w in page["items"]) == [
        "Malý princ",
        "Nočný let",
        "Žltá rozprávka",
    ]
    prince = next(w for w in page["items"] if w["title"] == "Malý princ")
    assert prince["authors"] == ["Antoine de Saint-Exupéry"]
    detail = admin.get(_url(copy, f"works/{prince['id']}/detail")).json()
    cover = detail["editions"][0]["cover_id"]
    assert cover
    assert admin.get(_url(copy, f"media/{cover}?size=200")).status_code == 200
    item = detail["items"][0]
    shelf = admin.get(_url(copy, f"shelves/{item['shelf_id']}")).json()
    assert shelf["name"] == "Tretia"

    # readings, loans, lists, notes, views, wishes, shelf photos came along
    readings = admin.get(_url(copy, "readings")).json()["items"]
    assert len(readings) == 1
    assert len(readings[0]["participants"]) == 2
    loans = admin.get(_url(copy, "loans")).json()["items"]
    assert loans[0]["due_on"] == "2027-01-15"
    lists = admin.get(_url(copy, "lists")).json()["items"]
    assert lists[0]["name"] == "Na leto"
    notes = admin.get(_url(copy, "notes")).json()["items"]
    assert sorted(n["personal"] for n in notes) == [False, True]
    views = admin.get(_url(copy, "views")).json()["items"]
    assert views[0]["personal"] is True
    assert admin.get(_url(copy, "wishes")).json()["items"]
    assert admin.get(_url(copy, "shelf-photos")).json()["items"]

    # the importer is "me" in the new library: one household person, not two
    people = admin.get(_url(copy, "people")).json()["items"]
    assert [p["name"] for p in people].count("Admin") == 1

    # the source library is untouched
    assert len(admin.get(_url(library, "browse")).json()["items"]) == 3


def test_import_streams_progress(admin: Client, library: str, settings: Settings) -> None:
    _rich_library(admin, library)
    r = admin.post(
        "/api/v1/libraries/import",
        files={"file": ("export.zip", _export(admin, library), "application/zip")},
        data={"name": "Kópia s priebehom"},
        headers={"accept": "text/event-stream"},
    )
    assert r.status_code == 200, r.text
    events = sse(r.text)
    progress = [data for kind, data in events if kind == "progress"]
    assert progress[-1]["done"] == progress[-1]["total"] > 10
    kind, out = events[-1]
    assert kind == "result"
    assert out["name"] == "Kópia s priebehom"
    assert out["counts"]["work"] == 3
    assert len(admin.get(_url(out["library_id"], "browse")).json()["items"]) == 3
    # the copy of the upload is gone
    assert not list(settings.data_dir.glob(".import-*"))

    # a broken archive is refused before the stream starts... or as an error event
    r = admin.post(
        "/api/v1/libraries/import",
        files={"file": ("export.zip", b"not a zip", "application/zip")},
        headers={"accept": "text/event-stream"},
    )
    kind, error = sse(r.text)[-1]
    assert (kind, error["error"]["code"]) == ("error", "import_invalid")
    assert not list(settings.data_dir.glob(".import-*"))


def test_personal_records_of_others_stay_private(
    admin: Client, library: str, client_factory: Callable[[], Client]
) -> None:
    data = _setup(admin, library)
    editor = invite_and_register(admin, client_factory(), library, "editor", "e@example.org")
    _post(
        editor,
        library,
        "notes",
        {"work_id": data["prince"]["id"], "text": "Tajné", "personal": True},
    )
    archive = zipfile.ZipFile(io.BytesIO(_export(admin, library)))
    assert "Tajné" not in archive.read("data/note.json").decode()
    # the editor's own export has it
    archive = zipfile.ZipFile(io.BytesIO(_export(editor, library)))
    assert "Tajné" in archive.read("data/note.json").decode()


def test_access(admin: Client, library: str, outsider: Client) -> None:
    assert outsider.get(_url(library, "export/library.zip")).status_code == 404
    anonymous = Client(admin.http.app)
    assert anonymous.get(_url(library, "export/library.zip")).status_code == 401
    assert _import(anonymous, _export(admin, library)).status_code == 401


def _zip(files: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


def test_bad_archives_are_refused(admin: Client) -> None:
    before = len(admin.get("/api/v1/libraries").json())
    assert _import(admin, b"not a zip").json()["error"]["code"] == "import_invalid"
    assert _import(admin, _zip({"x.txt": b"x"})).json()["error"]["code"] == "import_invalid"
    wrong = json.dumps({"format": "other", "version": 1}).encode()
    assert _import(admin, _zip({"manifest.json": wrong})).status_code == 422
    newer = json.dumps({"format": "polica-library", "version": 99}).encode()
    assert (
        _import(admin, _zip({"manifest.json": newer})).json()["error"]["code"] == "import_version"
    )
    # a zip bomb: a huge, extremely compressible entry
    manifest = json.dumps({"format": "polica-library", "version": 1, "library": {}}).encode()
    bomb = _zip({"manifest.json": manifest, "data/work.json": b"[" + b" " * (50 * 1024**2) + b"]"})
    r = _import(admin, bomb)
    assert r.json()["error"]["code"] == "import_invalid"
    # broken records: nothing is created
    broken = _zip({"manifest.json": manifest, "data/work.json": b'[{"title": "bez id"}]'})
    assert _import(admin, broken).status_code == 422
    assert len(admin.get("/api/v1/libraries").json()) == before


def test_import_is_one_undoable_operation(admin: Client, library: str) -> None:
    _setup(admin, library)
    copy = _import(admin, _export(admin, library)).json()["library_id"]
    history = admin.get(_url(copy, "history")).json()
    groups = {h["group_id"] for h in history if h["source"] == "import"}
    assert len(groups) == 1
    r = admin.post(_url(copy, f"history/{groups.pop()}/revert"))
    assert r.status_code == 200, r.text
    assert admin.get(_url(copy, "browse")).json()["items"] == []
