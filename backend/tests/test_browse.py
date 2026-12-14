from typing import Any

from tests.conftest import Client


def _url(library: str, path: str) -> str:
    return f"/api/v1/libraries/{library}/{path}"


def _post(c: Client, library: str, path: str, body: dict[str, Any]) -> dict[str, Any]:
    r = c.post(_url(library, path), json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _book(
    c: Client,
    library: str,
    title: str,
    author_id: str,
    fmt: str = "print_book",
    isbn: str | None = None,
    shelf_id: str | None = None,
    year: int | None = None,
) -> dict[str, Any]:
    work = _post(
        c,
        library,
        "works",
        {
            "title": title,
            "contributors": [{"creator_id": author_id}],
            "first_published_year": year,
        },
    )
    edition = _post(
        c, library, "editions", {"format": fmt, "work_ids": [work["id"]], "isbn13": isbn}
    )
    _post(
        c,
        library,
        "items",
        {
            "edition_id": edition["id"],
            "kind": "digital" if fmt == "ebook" else "physical",
            "shelf_id": shelf_id,
        },
    )
    return work


def _setup(c: Client, library: str) -> dict[str, Any]:
    room = _post(c, library, "rooms", {"name": "Obývačka"})
    case = _post(c, library, "bookcases", {"name": "Biely regál", "room_id": room["id"]})
    shelf = _post(c, library, "shelves", {"name": "Tretia", "bookcase_id": case["id"]})
    exupery = _post(c, library, "creators", {"name": "Antoine de Saint-Exupéry"})
    bystra = _post(c, library, "creators", {"name": "Ľubica Bystrá"})
    prince = _book(
        c,
        library,
        "Malý princ",
        exupery["id"],
        isbn="9788055604107",
        shelf_id=shelf["id"],
        year=1943,
    )
    night = _book(c, library, "Nočný let", exupery["id"], fmt="ebook", year=1931)
    tale = _book(c, library, "Žltá rozprávka", bystra["id"])
    return {"room": room, "shelf": shelf, "prince": prince, "night": night, "tale": tale}


def _titles(c: Client, library: str, query: str = "") -> list[str]:
    r = c.get(_url(library, "browse") + query)
    assert r.status_code == 200, r.text
    return [w["title"] for w in r.json()["items"]]


def test_browse_search_filter_sort(admin: Client, library: str) -> None:
    data = _setup(admin, library)

    page = admin.get(_url(library, "browse")).json()
    assert page["total"] == 3
    card = next(w for w in page["items"] if w["title"] == "Malý princ")
    assert card["authors"] == ["Antoine de Saint-Exupéry"]
    assert card["formats"] == ["print_book"]
    assert card["item_count"] == 1

    # diacritics- and case-insensitive, title or author, all terms must match
    assert _titles(admin, library, "?q=maly") == ["Malý princ"]
    assert sorted(_titles(admin, library, "?q=EXUPERY")) == ["Malý princ", "Nočný let"]
    assert _titles(admin, library, "?q=exupery%20nocny") == ["Nočný let"]
    assert _titles(admin, library, "?q=bystra") == ["Žltá rozprávka"]
    assert _titles(admin, library, "?q=978-80-556-0410-7") == ["Malý princ"]
    assert _titles(admin, library, "?q=100%25") == []  # LIKE wildcards are escaped

    assert _titles(admin, library, "?format=ebook") == ["Nočný let"]
    assert _titles(admin, library, f"?room_id={data['room']['id']}") == ["Malý princ"]
    assert _titles(admin, library, f"?shelf_id={data['shelf']['id']}") == ["Malý princ"]
    assert _titles(admin, library, "?unplaced=true") == ["Žltá rozprávka"]

    assert _titles(admin, library, "?sort=year") == ["Nočný let", "Malý princ", "Žltá rozprávka"]
    assert _titles(admin, library, "?sort=added&desc=true")[0] == "Žltá rozprávka"
    assert _titles(admin, library, "?sort=title&limit=1&offset=1") == ["Nočný let"]

    # deleted works disappear
    w = data["tale"]
    assert (
        admin.delete(_url(library, f"works/{w['id']}?version={w['version']}&cascade=true"))
    ).status_code == 204
    assert admin.get(_url(library, "browse")).json()["total"] == 2


def test_work_detail_and_locations(admin: Client, library: str) -> None:
    data = _setup(admin, library)
    r = admin.get(_url(library, f"works/{data['prince']['id']}/detail"))
    assert r.status_code == 200, r.text
    detail = r.json()
    assert detail["work"]["title"] == "Malý princ"
    assert [c["name"] for c in detail["creators"]] == ["Antoine de Saint-Exupéry"]
    assert len(detail["editions"]) == 1
    assert len(detail["items"]) == 1
    assert detail["shelves"] == [
        {
            "shelf_id": data["shelf"]["id"],
            "shelf": "Tretia",
            "bookcase_id": detail["shelves"][0]["bookcase_id"],
            "bookcase": "Biely regál",
            "room_id": data["room"]["id"],
            "room": "Obývačka",
        }
    ]

    tree = admin.get(_url(library, "locations")).json()
    assert tree["unplaced_items"] == 1  # the printed fairy tale; the ebook is digital
    [room] = tree["rooms"]
    assert room["name"] == "Obývačka"
    assert room["bookcases"][0]["shelves"][0]["item_count"] == 1


def test_browse_idor(admin: Client, library: str, outsider: Client) -> None:
    data = _setup(admin, library)
    work_id = data["prince"]["id"]
    for path in ("browse", "browse/ids", "locations", f"works/{work_id}/detail", "wishes/overview"):
        assert outsider.get(_url(library, path)).status_code == 404, path
    own = outsider.get("/api/v1/libraries").json()[0]["id"]
    assert outsider.get(_url(own, f"works/{work_id}/detail")).status_code == 404
    assert outsider.get(_url(own, "browse")).json()["total"] == 0


def test_people_me_and_creator_lookup(admin: Client, library: str, outsider: Client) -> None:
    me = admin.get(_url(library, "people/me"))
    assert me.status_code == 200, me.text
    assert me.json()["kind"] == "household"

    _post(admin, library, "creators", {"name": "Antoine de Saint-Exupéry"})
    found = admin.get(_url(library, "creators/lookup"), params={"name": "ANTOINE DE SAINT-EXUPERY"})
    assert found.json()["name"] == "Antoine de Saint-Exupéry"
    assert admin.get(_url(library, "creators/lookup"), params={"name": "Nikto"}).json() is None

    for path in ("people/me", "creators/lookup?name=Antoine"):
        assert outsider.get(_url(library, path)).status_code == 404, path


def test_wishes_overview(admin: Client, library: str, outsider: Client) -> None:
    data = _setup(admin, library)
    me = admin.get(_url(library, "people/me")).json()
    for work, kind, priority in (("tale", "read", 0), ("prince", "buy", 2), ("night", "read", 3)):
        _post(
            admin,
            library,
            "wishes",
            {
                "person_id": me["id"],
                "work_id": data[work]["id"],
                "kind": kind,
                "priority": priority,
            },
        )
    r = admin.delete(_url(library, f"works/{data['tale']['id']}"), params={"cascade": True})
    assert r.status_code == 204, r.text

    rows = admin.get(_url(library, "wishes/overview")).json()
    assert [(w["work"]["title"], w["wish"]["kind"]) for w in rows] == [
        ("Nočný let", "read"),
        ("Malý princ", "buy"),
    ]
    assert rows[0]["work"]["authors"] == ["Antoine de Saint-Exupéry"]
    own = outsider.get("/api/v1/libraries").json()[0]["id"]
    assert outsider.get(_url(own, "wishes/overview")).json() == []


def test_browse_details_for_table_columns(admin: Client, library: str) -> None:
    data = _setup(admin, library)
    plain = admin.get(_url(library, "browse")).json()["items"]
    assert all(w["details"] is None for w in plain)
    items = admin.get(_url(library, "browse"), params={"details": "true"}).json()["items"]
    prince = next(w for w in items if w["id"] == data["prince"]["id"])
    d = prince["details"]
    assert d["isbns"] == ["9788055604107"]
    assert d["locations"] == ["Obývačka › Biely regál › Tretia"]
    assert d["read_by"] == []
    assert d["added"]


def test_browse_ids_for_select_all(admin: Client, library: str) -> None:
    data = _setup(admin, library)
    every = admin.get(_url(library, "browse/ids")).json()
    assert every["total"] == len(every["ids"]) == admin.get(_url(library, "browse")).json()["total"]
    some = admin.get(_url(library, "browse/ids"), params={"q": "princ"}).json()
    assert some["ids"] == [data["prince"]["id"]]
