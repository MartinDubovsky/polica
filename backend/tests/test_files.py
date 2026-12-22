"""Ebook and audiobook files: reading them, uploads, matching, the drop-in folder,
the layout on disk, trash, settings, export and access control."""

import json
import os
import time
from pathlib import Path
from typing import Any

import pytest

from polica.api.deps import AppState
from polica.config import Settings
from polica.filejobs import FileWorker
from polica.files import names
from polica.files.probe import FileProblem, probe
from tests import bookfiles as bf
from tests.conftest import Client, FakeUpstream, invite_and_register
from tests.test_browse import _post, _url


@pytest.fixture
def worker(app: Any, settings: Settings) -> FileWorker:
    settings.library_dir.mkdir()
    settings.dropin_dir.mkdir()
    state: AppState = app.state.polica
    assert state.files is not None
    state.files.tick()
    return state.files


def _write(path: Path, data: bytes, *, age: int = 60) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    past = time.time() - age
    os.utime(path, (past, past))
    return path


def _start(c: Client, library: str, files: list[tuple[str, bytes]], **extra: Any) -> dict[str, Any]:
    body = {"files": [{"name": n, "size": len(d)} for n, d in files], **extra}
    r = c.post(_url(library, "file-imports"), json=body)
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def upload(
    c: Client, worker: FileWorker, library: str, files: list[tuple[str, bytes]], **extra: Any
) -> dict[str, Any]:
    """Upload, let the worker run, and return the import."""
    started = _start(c, library, files, **extra)
    base = _url(library, f"file-imports/{started['id']}")
    for i, (_, data) in enumerate(files):
        r = c.put(f"{base}/files/{i}?offset=0", content=data)
        assert r.status_code == 200, r.text
    assert c.post(f"{base}/finish").status_code == 200
    worker.tick()
    return _import(c, library, started["id"])


def _import(c: Client, library: str, import_id: str) -> dict[str, Any]:
    rows = c.get(_url(library, "file-imports")).json()["imports"]
    return next(r for r in rows if r["id"] == import_id)


def _detail(c: Client, library: str, work_id: str) -> dict[str, Any]:
    r = c.get(_url(library, f"works/{work_id}/detail"))
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


def _tree(root: Path) -> list[str]:
    return sorted(str(p.relative_to(root)) for p in root.rglob("*") if p.is_file())


# ---------------------------------------------------------------- reading files


def test_epub_metadata(tmp_path: Path) -> None:
    extra = (
        "<dc:date>2019-05-01</dc:date><dc:publisher>Vlna</dc:publisher>"
        "<dc:description>&lt;p&gt;O &lt;b&gt;mori&lt;/b&gt;&lt;/p&gt;</dc:description>"
        '<dc:contributor opf:role="trl">Hudák, Peter</dc:contributor>'
        '<meta name="calibre:series" content="Prístav"/>'
        '<meta name="calibre:series_index" content="2.0"/>'
    )
    data = bf.epub(authors=["Lesná, Eva"], isbn=bf.ISBN, extra=extra, cover=bf.jpeg())
    p = probe(_write(tmp_path / "a.epub", data))
    assert (p.title, p.authors, p.translators) == (
        "Hvezdár z prístavu",
        ["Eva Lesná"],
        ["Peter Hudák"],
    )
    assert (p.year, p.publisher, p.language, p.isbn) == (2019, "Vlna", "sk", bf.ISBN)
    assert (p.description, p.series, p.series_position) == ("O mori", "Prístav", 2)
    assert p.cover
    assert p.strong


def test_isbn_in_the_text_of_an_epub(tmp_path: Path) -> None:
    p = probe(_write(tmp_path / "a.epub", bf.epub(text="Vydalo Vlna. ISBN: 978-80-8123-456-9")))
    assert (p.isbn, p.text_isbn) == (None, bf.ISBN)


def test_mp3_and_m4b_metadata(tmp_path: Path) -> None:
    data = bf.mp3(
        10, cover=bf.jpeg(), chapters=[(0, "Úvod"), (5, "Prístav")],
        TALB="Hvezdár", TIT2="Prvá časť", TPE2="Eva Lesná", TCOM="Ján Hlas", TRCK="3/12",
    )  # fmt: skip
    p = probe(_write(tmp_path / "a.mp3", data))
    assert (p.title, p.track_title, p.track) == ("Hvezdár", "Prvá časť", 3)
    assert (p.authors, p.narrators) == (["Eva Lesná"], ["Ján Hlas"])
    assert p.duration == pytest.approx(10, abs=0.1)
    assert [c["title"] for c in p.chapters] == ["Úvod", "Prístav"]
    assert p.cover == bf.jpeg()

    data = bf.m4b(
        90, chapters=[(0, "Úvod"), (30, "Koniec")], title="Hvezdár", album="Hvezdár",
        artist="Eva Lesná", narrator="Ján Hlas", day="2020",
    )  # fmt: skip
    p = probe(_write(tmp_path / "a.m4b", data))
    assert (p.title, p.authors, p.narrators, p.year) == (
        "Hvezdár",
        ["Eva Lesná"],
        ["Ján Hlas"],
        2020,
    )
    assert p.duration == 90
    assert p.chapters == [{"title": "Úvod", "start": 0}, {"title": "Koniec", "start": 30}]


def test_pdf_metadata(tmp_path: Path) -> None:
    p = probe(_write(tmp_path / "a.pdf", bf.pdf(title="Hvezdar", author="Eva Lesna")))
    assert (p.title, p.authors, p.page_count, p.text_isbn) == ("Hvezdar", ["Eva Lesna"], 1, bf.ISBN)
    assert p.cover
    assert not p.strong


@pytest.mark.parametrize(
    ("name", "data", "code"),
    [
        ("a.epub", bf.epub(files={"META-INF/rights.xml": "<rights/>"}), "drm"),
        (
            "b.epub",
            bf.epub(
                files={
                    "META-INF/encryption.xml": "<encryption><EncryptedData><EncryptionMethod "
                    'Algorithm="http://www.w3.org/2001/04/xmlenc#aes128-cbc"/></EncryptedData>'
                    "</encryption>"
                }
            ),
            "drm",
        ),
        ("c.m4b", bf.m4b(codec="aavd"), "drm"),
        ("d.epub", bf.epub(files={"bomb.txt": b"\0" * (40 * 1024**2)}), "suspicious_archive"),
        ("e.epub", bf.epub()[:400], "unsupported_format"),
        ("f.pdf", b"%PDF-1.4 nothing here", "damaged"),
        ("g.mp3", b"just some text", "unsupported_format"),
    ],
)
def test_files_that_are_refused(tmp_path: Path, name: str, data: bytes, code: str) -> None:
    with pytest.raises(FileProblem) as e:
        probe(_write(tmp_path / name, data))
    assert e.value.code == code


def test_mangled_fonts_are_not_copy_protection(tmp_path: Path) -> None:
    font = (
        '<encryption><EncryptedData><EncryptionMethod Algorithm="'
        'http://www.idpf.org/2008/embedding"/></EncryptedData></encryption>'
    )
    data = bf.epub(files={"META-INF/encryption.xml": font})
    assert probe(_write(tmp_path / "a.epub", data)).title


def test_names_are_safe() -> None:
    assert names.clean_name("../../etc/passwd") == "etc passwd"
    assert names.clean_name("Kto? Čo: ako") == "Kto Čo - ako"
    assert names.clean_name("CON") == "_CON"
    assert len(names.clean_name("ž" * 500).encode()) <= names.MAX_BYTES
    values = {"author": "A/B", "title": "..", "year": ""}
    assert str(names.fill("{author}/{title} ({year})", values)) == "A B"
    assert not names.check_template("../{title}", folders=True)
    assert not names.check_template("{title}/{password}", folders=True)
    assert not names.check_template("{author}", folders=True)
    with pytest.raises(ValueError, match="outside"):
        names.inside(Path("/tmp/x"), "../y")  # noqa: S108


# ---------------------------------------------------------------- upload and matching


def test_upload_becomes_a_book(
    admin: Client, library: str, worker: FileWorker, settings: Settings
) -> None:
    target = _post(admin, library, "lists", {"name": "E-knihy"})
    r = admin.patch(_url(library, "file-settings"), json={"list_id": target["id"]})
    assert r.status_code == 200, r.text
    data = bf.epub(isbn=bf.ISBN, cover=bf.jpeg(), extra="<dc:date>2019</dc:date>")
    done = upload(admin, worker, library, [("kniha.epub", data)])
    assert done["status"] == "done", done
    d = _detail(admin, library, done["work"]["id"])
    assert d["work"]["title"] == "Hvezdár z prístavu"
    assert d["editions"][0]["format"] == "ebook"
    assert d["editions"][0]["isbn13"] == bf.ISBN
    assert d["editions"][0]["cover_id"]
    assert d["items"][0]["kind"] == "digital"
    assert [x["name"] for x in d["lists"]] == ["E-knihy"]
    (file,) = d["files"]
    assert (file["format"], file["size_bytes"]) == ("epub", len(data))
    worker.tick()
    folder = "Eva Lesná/Hvezdár z prístavu (2019)"
    assert _tree(settings.library_dir) == [
        f"{folder}/Hvezdár z prístavu - Eva Lesná.epub",
        f"{folder}/cover.jpg",
        f"{folder}/metadata.json",
    ]
    meta = json.loads((settings.library_dir / folder / "metadata.json").read_text())
    assert meta["work"]["authors"] == ["Eva Lesná"]
    assert meta["editions"][0]["files"][0]["sha256"] == file["sha256"]

    r = admin.get(_url(library, f"files/{file['id']}/content"))
    assert r.content == data
    assert r.headers["content-disposition"].startswith("attachment")
    r = admin.get(_url(library, f"files/{file['id']}/content"), headers={"Range": "bytes=0-3"})
    assert (r.status_code, r.content) == (206, data[:4])

    # the whole import is one operation
    r = admin.post(_url(library, f"history/{done['group_id']}/revert"))
    assert r.status_code == 200, r.text
    assert admin.get(_url(library, "browse")).json()["total"] == 0


def test_chunks_continue_where_they_stopped(
    admin: Client, library: str, worker: FileWorker
) -> None:
    data = bf.epub()
    row = _start(admin, library, [("a.epub", data)])
    url = _url(library, f"file-imports/{row['id']}")
    assert admin.put(f"{url}/files/0?offset=0", content=data[:100]).json() == {"received": 100}
    r = admin.put(f"{url}/files/0?offset=0", content=data[:100])
    assert (r.status_code, r.json()["error"]["details"]["received"]) == (409, 100)
    assert admin.post(f"{url}/finish").json()["error"]["code"] == "upload_incomplete"
    assert admin.put(f"{url}/files/0?offset=100", content=data[100:] + b"x").status_code == 422
    assert admin.put(f"{url}/files/0?offset=100", content=data[100:]).status_code == 200
    assert admin.post(f"{url}/finish").json()["status"] == "pending"
    assert admin.put(f"{url}/files/0?offset=0", content=b"x").status_code == 409


def test_upload_limits(admin: Client, library: str, worker: FileWorker) -> None:
    def start(*files: tuple[str, int]) -> str:
        r = admin.post(
            _url(library, "file-imports"),
            json={"files": [{"name": n, "size": s} for n, s in files]},
        )
        assert r.status_code >= 400
        return str(r.json()["error"]["code"])

    assert start(("a.mobi", 10)) == "unsupported_format"
    assert start(("a.epub", 5000 * 1024**2)) == "file_too_large"
    assert start(("a.epub", 10), ("b.epub", 10)) == "invalid_input"


def test_second_format_joins_the_book(
    admin: Client, library: str, worker: FileWorker, settings: Settings
) -> None:
    first = upload(admin, worker, library, [("a.epub", bf.epub(isbn=bf.ISBN))])
    second = upload(admin, worker, library, [("a.pdf", bf.pdf())])
    assert second["status"] == "done", second
    audio = bf.m4b(title="Hvezdár z prístavu", album="Hvezdár z prístavu", artist="Eva Lesná")
    third = upload(admin, worker, library, [("a.m4b", audio)])
    assert third["status"] == "done", third
    assert {x["work"]["id"] for x in (first, second, third)} == {first["work"]["id"]}
    d = _detail(admin, library, first["work"]["id"])
    assert sorted(e["format"] for e in d["editions"]) == ["audiobook", "ebook"]
    assert len(d["items"]) == 2  # EPUB and PDF are one copy
    assert sorted(f["format"] for f in d["files"]) == ["epub", "m4b", "pdf"]
    worker.tick()
    assert sum(1 for p in _tree(settings.library_dir) if p.endswith(".json")) == 1


def test_ebook_of_a_printed_book(admin: Client, library: str, worker: FileWorker) -> None:
    r = admin.post(
        _url(library, "books"),
        json={
            "work": {"title": "Hvezdár z prístavu", "authors": ["Eva Lesná"]},
            "edition": {"format": "print_book", "isbn": bf.ISBN},
            "item": {},
        },
    )
    data = bf.epub(title="Hvezdár z prístavu: román", text="ISBN 978-80-8123-456-9")
    done = upload(admin, worker, library, [("a.epub", data)])
    assert done["status"] == "done", done
    assert done["work"]["id"] == r.json()["work_id"]
    d = _detail(admin, library, done["work"]["id"])
    ebook = next(e for e in d["editions"] if e["format"] == "ebook")
    assert ebook["isbn13"] is None  # that number belongs to the paper book


def test_uncertain_files_wait(admin: Client, library: str, worker: FileWorker) -> None:
    row = upload(admin, worker, library, [("scan_0012.pdf", bf.pdf(text="nothing"))])
    assert (row["status"], row["reason"]) == ("review", "uncertain_metadata")
    assert row["found"]["cover"]
    assert admin.get(_url(library, f"file-imports/{row['id']}/cover")).status_code == 200
    assert admin.get(_url(library, "file-imports/waiting")).json() == {"waiting": 1}
    r = admin.post(
        _url(library, f"file-imports/{row['id']}/accept"),
        json={"title": "Mapa pobrežia", "authors": ["Ján Vlk"], "year": 1998, "isbn": "zle"},
    )
    assert r.json()["error"]["code"] == "invalid_isbn"
    r = admin.post(
        _url(library, f"file-imports/{row['id']}/accept"),
        json={"title": "Mapa pobrežia", "authors": ["Ján Vlk"], "year": 1998},
    )
    assert r.status_code == 200, r.text
    d = _detail(admin, library, r.json()["work"]["id"])
    assert d["work"]["title"] == "Mapa pobrežia"
    assert d["editions"][0]["published_year"] == 1998
    r = admin.post(_url(library, f"file-imports/{row['id']}/accept"), json={})
    assert r.json()["error"]["code"] == "not_waiting"


def test_same_and_similar_files(
    admin: Client, library: str, worker: FileWorker, settings: Settings
) -> None:
    data = bf.epub()
    first = upload(admin, worker, library, [("a.epub", data)])
    again = upload(admin, worker, library, [("b.epub", data)])
    assert (again["status"], again["reason"]) == ("duplicate", "same_file")
    assert again["candidates"][0]["id"] == first["work"]["id"]
    assert admin.delete(_url(library, f"file-imports/{again['id']}")).status_code == 204
    other = upload(admin, worker, library, [("c.epub", bf.epub(text="Iný text."))])
    assert (other["status"], other["reason"]) == ("review", "same_format_exists")
    close = upload(admin, worker, library, [("d.epub", bf.epub(title="Hvezdár z prístavov"))])
    assert (close["status"], close["reason"]) == ("review", "similar_exists")
    # keeping both: a second copy, its name does not collide
    r = admin.post(
        _url(library, f"file-imports/{other['id']}/accept"), json={"work_id": first["work"]["id"]}
    )
    assert r.status_code == 200, r.text
    epubs = [p for p in _tree(settings.library_dir) if p.endswith(".epub") and p[0] != "."]
    assert len(epubs) == 2
    assert epubs[0].endswith("(2).epub")


def test_automatic_adding_can_be_off(admin: Client, library: str, worker: FileWorker) -> None:
    admin.patch(_url(library, "file-settings"), json={"auto_add": False})
    row = upload(admin, worker, library, [("a.epub", bf.epub())])
    assert (row["status"], row["reason"]) == ("review", "auto_off")
    assert row["found"]["title"] == "Hvezdár z prístavu"


def test_file_added_from_the_page_of_a_book(
    admin: Client, library: str, worker: FileWorker
) -> None:
    r = admin.post(
        _url(library, "books"),
        json={"work": {"title": "Celkom iná"}, "edition": {"format": "print_book"}},
    )
    work_id = r.json()["work_id"]
    row = upload(admin, worker, library, [("a.epub", bf.epub())], work_id=work_id)
    assert (row["status"], row["work"]["id"]) == ("done", work_id)
    ebook = next(e for e in _detail(admin, library, work_id)["editions"] if e["format"] == "ebook")
    assert ebook["title"] == "Hvezdár z prístavu"


def test_protected_and_damaged_files_fail(admin: Client, library: str, worker: FileWorker) -> None:
    row = upload(
        admin, worker, library, [("a.epub", bf.epub(files={"META-INF/rights.xml": "<r/>"}))]
    )
    assert (row["status"], row["reason"]) == ("failed", "drm")
    r = admin.post(_url(library, f"file-imports/{row['id']}/accept"), json={"title": "X"})
    assert r.status_code == 409
    row = upload(admin, worker, library, [("a.epub", b"PK\x03\x04 nonsense")])
    assert (row["status"], row["reason"]) == ("failed", "unsupported_format")


def test_catalogues_complete_an_ebook(
    admin: Client, library: str, worker: FileWorker, upstream: FakeUpstream
) -> None:
    upstream.json(
        "googleapis.com/books",
        {
            "items": [
                {
                    "volumeInfo": {
                        "title": "Hvezdár z prístavu",
                        "authors": ["Eva Lesná"],
                        "publisher": "Vlna",
                        "publishedDate": "2018",
                        "description": "Román o mori.",
                        "industryIdentifiers": [{"type": "ISBN_13", "identifier": bf.ISBN}],
                    }
                }
            ]
        },
    )
    row = upload(admin, worker, library, [("hvezdar.pdf", bf.pdf(title="Hvezdar z pristavu"))])
    assert row["status"] == "done", row
    d = _detail(admin, library, row["work"]["id"])
    assert d["work"]["description"] == "Román o mori."
    assert (d["editions"][0]["publisher"], d["editions"][0]["published_year"]) == ("Vlna", 2018)
    # the number printed in the text belongs to another book: it is not used
    row = upload(admin, worker, library, [("x.pdf", bf.pdf(title="Varenie pre dvoch"))])
    assert (row["status"], row["found"]["isbn"]) == ("review", None)


# ---------------------------------------------------------------- the library directory


def test_files_follow_the_title(
    admin: Client, library: str, worker: FileWorker, settings: Settings
) -> None:
    tracks = [
        (f"{n}.mp3", bf.mp3(2, TALB="Hvezdár", TPE1="Eva Lesná", TIT2=f"Kapitola {n}", TRCK=str(n)))
        for n in (10, 2, 1)
    ]
    done = upload(admin, worker, library, tracks)
    assert done["status"] == "done", done
    d = _detail(admin, library, done["work"]["id"])
    assert [f["title"] for f in d["files"]] == ["Kapitola 1", "Kapitola 2", "Kapitola 10"]
    assert d["editions"][0]["duration_seconds"] == 6
    root = settings.library_dir
    assert _tree(root)[0] == "Eva Lesná/Hvezdár/Hvezdár - Eva Lesná - 01.mp3"

    versions = [f["version"] for f in d["files"]]
    r = admin.patch(
        _url(library, f"works/{d['work']['id']}"),
        json={"title": "Hvezdár z prístavu", "version": d["work"]["version"]},
    )
    assert r.status_code == 200, r.text
    creator = d["creators"][0]
    admin.patch(
        _url(library, f"creators/{creator['id']}"),
        json={"name": "Eva Horská", "version": creator["version"]},
    )
    worker.tick()
    folder = "Eva Horská/Hvezdár z prístavu"
    assert _tree(root) == [
        *(f"{folder}/Hvezdár z prístavu - Eva Horská - 0{n}.mp3" for n in (1, 2, 3)),
        f"{folder}/metadata.json",
    ]
    assert not (root / "Eva Lesná").exists()
    # moving is not a change of the record
    files = _detail(admin, library, d["work"]["id"])["files"]
    assert [f["version"] for f in files] == versions

    # two tracks swap places
    for f, position in ((files[0], 1), (files[1], 0)):
        r = admin.patch(
            _url(library, f"files/{f['id']}"), json={"position": position, "version": f["version"]}
        )
        assert r.status_code == 200, r.text
    worker.tick()
    first = root / folder / "Hvezdár z prístavu - Eva Horská - 01.mp3"
    assert first.read_bytes() == tracks[1][1]

    r = admin.patch(
        _url(library, "file-settings"),
        json={"folder_template": "{title}", "name_template": "{title}"},
    )
    assert r.status_code == 200, r.text
    worker.tick()
    assert _tree(root)[0] == "Hvezdár z prístavu/Hvezdár z prístavu - 01.mp3"
    r = admin.patch(_url(library, "file-settings"), json={"folder_template": "../{title}"})
    assert r.json()["error"]["code"] == "invalid_template"


def test_foreign_files_are_left_alone(
    admin: Client, library: str, worker: FileWorker, settings: Settings
) -> None:
    folder = settings.library_dir / "Eva Lesná/Hvezdár z prístavu"
    mine = _write(folder / "Hvezdár z prístavu - Eva Lesná.epub", b"mine")
    meta = _write(folder / "metadata.json", b'{"mine": true}')
    done = upload(admin, worker, library, [("a.epub", bf.epub(cover=bf.jpeg()))])
    assert done["status"] == "done", done
    worker.tick()
    assert (mine.read_bytes(), meta.read_bytes()) == (b"mine", b'{"mine": true}')
    assert (folder / "Hvezdár z prístavu - Eva Lesná (2).epub").is_file()
    assert not (folder / "cover.jpg").exists()


def test_two_works_with_one_name_have_two_folders(
    admin: Client, library: str, worker: FileWorker, settings: Settings
) -> None:
    upload(admin, worker, library, [("a.epub", bf.epub())])
    row = upload(admin, worker, library, [("b.epub", bf.epub(text="Iná kniha."))])
    r = admin.post(_url(library, f"file-imports/{row['id']}/accept"), json={})
    assert r.status_code == 200, r.text
    worker.tick()
    folders = {p.name for p in (settings.library_dir / "Eva Lesná").iterdir()}
    assert folders == {"Hvezdár z prístavu", "Hvezdár z prístavu (2)"}


def test_interrupted_move_heals(
    admin: Client, library: str, worker: FileWorker, settings: Settings
) -> None:
    done = upload(admin, worker, library, [("a.epub", bf.epub())])
    file = _detail(admin, library, done["work"]["id"])["files"][0]
    path = settings.library_dir / "Eva Lesná/Hvezdár z prístavu/Hvezdár z prístavu - Eva Lesná.epub"
    path.rename(path.with_name(f".{file['id']}.epub"))
    url = _url(library, f"files/{file['id']}/content")
    assert admin.get(url).json()["error"]["code"] == "file_missing"
    worker._first = True  # as after a restart
    worker.tick()
    assert path.is_file()
    assert admin.get(url).status_code == 200


def test_trash_and_deleting_for_good(
    admin: Client, library: str, worker: FileWorker, settings: Settings
) -> None:
    done = upload(admin, worker, library, [("a.epub", bf.epub())])
    file = _detail(admin, library, done["work"]["id"])["files"][0]
    url = _url(library, f"files/{file['id']}")
    assert admin.delete(f"{url}/purge").json()["error"]["code"] == "not_in_trash"
    assert admin.delete(f"{url}?version={file['version']}").status_code == 204
    assert _detail(admin, library, done["work"]["id"])["files"] == []
    assert admin.get(f"{url}/content").status_code == 404
    assert any(p.endswith(".epub") for p in _tree(settings.library_dir))
    assert admin.post(f"{url}/restore").status_code == 200
    assert admin.get(f"{url}/content").status_code == 200
    # deleting the copy takes its files along
    item = _detail(admin, library, done["work"]["id"])["items"][0]
    r = admin.delete(_url(library, f"items/{item['id']}"))
    assert r.json()["error"]["details"]["dependants"] == {"file": 1}
    assert admin.delete(_url(library, f"items/{item['id']}?cascade=true")).status_code == 204
    assert admin.delete(f"{url}/purge").status_code == 204
    assert _tree(settings.library_dir) == []
    assert admin.get(url).status_code == 404


# ---------------------------------------------------------------- drop-in folder


def test_dropin(admin: Client, library: str, worker: FileWorker, settings: Settings) -> None:
    root = settings.dropin_dir
    _write(root / "loose.epub", bf.epub(title="Voľná"))
    calibre = root / "Lesná, Eva" / "Curated (12)"
    _write(calibre / "x.epub", bf.epub(title="bad title", authors=["Neznámy"]))
    _write(calibre / "metadata.opf", bf.opf("Pekný názov", ["Eva Lesná"]).encode())
    _write(calibre / "cover.jpg", bf.jpeg())
    for disc in (1, 2):
        for n in (1, 2):
            tags = {"TALB": "Dlhá cesta", "TPE1": "Ján Vlk", "TRCK": str(n), "TPOS": str(disc)}
            data = bf.mp3(2, TIT2=f"{disc}-{n}", **tags)
            _write(root / "Dlhá cesta" / f"CD {disc}" / f"{n}.mp3", data)
    _write(root / "old.mobi", b"x")
    fresh = _write(root / "copying.epub", bf.epub(title="Kopíruje sa"), age=0)

    worker.tick()  # first seen: nothing is taken until it has not changed for a round
    assert admin.get(_url(library, "browse")).json()["total"] == 0
    worker.tick()
    page = admin.get(_url(library, "browse")).json()
    assert sorted(w["title"] for w in page["items"]) == ["Dlhá cesta", "Pekný názov", "Voľná"]
    long = next(w for w in page["items"] if w["title"] == "Dlhá cesta")
    titles = [f["title"] for f in _detail(admin, library, long["id"])["files"]]
    assert titles == ["1-1", "1-2", "2-1", "2-2"]
    nice = next(w for w in page["items"] if w["title"] == "Pekný názov")
    assert nice["cover_id"]
    assert _tree(root) == ["copying.epub", "old.mobi"]
    assert [p.name for p in root.iterdir() if p.is_dir()] == []
    status = admin.get("/api/v1/admin/dropin").json()
    assert (status["skipped"], status["waiting"]) == (["old.mobi"], 1)
    assert status["library_id"] == library
    os.utime(fresh, (time.time() - 60, time.time() - 60))
    worker.tick()
    worker.tick()
    assert not fresh.exists()


def test_dropin_goes_to_one_library(
    admin: Client, library: str, worker: FileWorker, settings: Settings, outsider: Client
) -> None:
    libs = {x["name"]: x["id"] for x in admin.get("/api/v1/libraries").json()}
    other = libs["Iná"]
    assert outsider.get("/api/v1/admin/dropin").status_code == 403
    assert outsider.put("/api/v1/admin/dropin", json={"library_id": other}).status_code == 403
    r = admin.put("/api/v1/admin/dropin", json={"library_id": other})
    assert (r.status_code, r.json()["library_id"]) == (200, other)
    assert admin.get(_url(other, "file-settings")).json()["dropin"] is True
    _write(settings.dropin_dir / "a.epub", bf.epub())
    worker.tick()
    worker.tick()
    assert admin.get(_url(library, "browse")).json()["total"] == 0
    assert admin.get(_url(other, "browse")).json()["total"] == 1


def test_dropin_without_a_library_directory(
    admin: Client, library: str, worker: FileWorker, settings: Settings
) -> None:
    path = _write(settings.dropin_dir / "a.epub", bf.epub())
    settings.library_dir.rmdir() if not (settings.library_dir / ".incoming").exists() else None
    worker.tick()
    worker.tick()
    assert path.exists()  # stays until there is somewhere to put it
    r = admin.post(_url(library, "file-imports"), json={"files": [{"name": "a.epub", "size": 1}]})
    assert (r.status_code, r.json()["error"]["code"]) == (503, "library_dir_unavailable")
    assert admin.get(_url(library, "file-imports")).json()["available"] is False


# ---------------------------------------------------------------- libraries, roles, export


def test_other_libraries_cannot_reach_files(
    admin: Client, library: str, worker: FileWorker, settings: Settings, outsider: Client
) -> None:
    other = next(x["id"] for x in admin.get("/api/v1/libraries").json() if x["name"] == "Iná")
    done = upload(admin, worker, library, [("a.epub", bf.epub())])
    waiting = upload(admin, worker, library, [("s.pdf", bf.pdf(text="x"))])
    file = _detail(admin, library, done["work"]["id"])["files"][0]["id"]
    for lib in (library, other):
        base = _url(lib, "")
        for path in (
            f"files/{file}", f"files/{file}/content", f"file-imports/{waiting['id']}/cover",
        ):  # fmt: skip
            assert outsider.get(base + path).status_code == 404, path
        assert outsider.delete(f"{base}files/{file}").status_code == 404
        assert outsider.delete(f"{base}files/{file}/purge").status_code in (403, 404)
        assert outsider.post(f"{base}files/{file}/restore").status_code == 404
        assert outsider.patch(f"{base}files/{file}", json={"version": 1}).status_code == 404
        one = f"{base}file-imports/{waiting['id']}"
        assert outsider.post(f"{one}/accept", json={"title": "X"}).status_code == 404
        assert outsider.post(f"{one}/retry").status_code == 404
        assert outsider.post(f"{one}/finish").status_code == 404
        assert outsider.put(f"{one}/files/0?offset=0", content=b"x").status_code == 404
        assert outsider.delete(one).status_code == 404
    for path in ("file-imports", "file-imports/waiting", "file-settings"):
        assert outsider.get(_url(library, path)).status_code == 404
    assert outsider.patch(_url(library, "file-settings"), json={}).status_code == 404
    body = {"files": [{"name": "a.epub", "size": 1}], "work_id": done["work"]["id"]}
    assert outsider.post(_url(library, "file-imports"), json=body).status_code == 404
    assert outsider.post(_url(other, "file-imports"), json=body).status_code == 404

    # the second library keeps its files in its own folder
    assert upload(outsider, worker, other, [("a.epub", bf.epub())])["status"] == "done"
    assert (settings.library_dir / "Iná" / "Eva Lesná").is_dir()


def test_roles(admin: Client, library: str, worker: FileWorker, client_factory: Any) -> None:
    viewer = invite_and_register(admin, client_factory(), library, "viewer", "v@example.org")
    editor = invite_and_register(admin, client_factory(), library, "editor", "e@example.org")
    done = upload(editor, worker, library, [("a.epub", bf.epub())])
    assert done["status"] == "done"
    file = _detail(viewer, library, done["work"]["id"])["files"][0]["id"]
    assert viewer.get(_url(library, f"files/{file}/content")).status_code == 200
    body = {"files": [{"name": "a.epub", "size": 1}]}
    assert viewer.post(_url(library, "file-imports"), json=body).status_code == 403
    assert viewer.get(_url(library, "file-imports")).status_code == 403
    assert editor.patch(_url(library, "file-settings"), json={}).status_code == 403
    assert editor.delete(_url(library, f"files/{file}")).status_code == 204
    assert editor.delete(_url(library, f"files/{file}/purge")).status_code == 403
    # there is no way to make a file record by hand
    assert admin.post(_url(library, "files"), json={}).status_code == 404


def test_export_and_import_with_files(
    admin: Client, library: str, worker: FileWorker, settings: Settings
) -> None:
    data = bf.epub()
    done = upload(admin, worker, library, [("a.epub", data)])
    plain = admin.get(_url(library, "export/library.zip"))
    full = admin.get(_url(library, "export/library.zip?files=true"))
    for content, expected in ((plain.content, 0), (full.content, 1)):
        r = admin.post(
            "/api/v1/libraries/import",
            files={"file": ("e.zip", content)},
            data={"name": f"Kópia {expected}"},
        )
        assert r.status_code == 201, r.text
        assert r.json()["counts"].get("file", 0) == expected, r.json()
        copy = r.json()["library_id"]
        work = admin.get(_url(copy, "browse")).json()["items"][0]
        files = _detail(admin, copy, work["id"])["files"]
        assert len(files) == expected
        for f in files:
            assert admin.get(_url(copy, f"files/{f['id']}/content")).content == data
            assert f["id"] != done["id"]
    assert (settings.library_dir / "Kópia 1").is_dir()
    assert [p for p in _tree(settings.library_dir) if p.startswith(".incoming")] == []


def test_clean_up(admin: Client, library: str, worker: FileWorker, settings: Settings) -> None:
    stray = settings.library_dir / ".incoming" / "stray"
    stray.mkdir(parents=True)
    os.utime(stray, (0, 0))
    worker._cleaned = None
    worker.tick()
    assert not stray.exists()
