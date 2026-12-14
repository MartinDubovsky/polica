"""CSV export and the print view of the filtered works."""

import csv
import io
from typing import Any

from tests.conftest import Client
from tests.test_browse import _post, _setup, _url


def _csv(c: Client, library: str, query: str = "") -> list[list[str]]:
    r = c.get(_url(library, "export/works.csv") + query)
    assert r.status_code == 200, r.text
    assert r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    text = r.content.decode("utf-8")
    assert text.startswith("﻿")
    delimiter = ";" if "delimiter=semicolon" in query else ","
    return list(csv.reader(io.StringIO(text[1:]), delimiter=delimiter))


def _details(admin: Client, library: str, data: dict[str, Any]) -> None:
    prince = admin.get(_url(library, f"works/{data['prince']['id']}/detail")).json()
    edition = prince["editions"][0]
    r = admin.patch(
        _url(library, f"editions/{edition['id']}"),
        json={"version": edition["version"], "publisher": "Slovart", "page_count": 96},
    )
    assert r.status_code == 200, r.text
    eva = _post(admin, library, "people", {"kind": "household", "name": "Eva"})
    _post(
        admin,
        library,
        "readings",
        {
            "work_id": data["prince"]["id"],
            "participants": [{"person_id": eva["id"]}],
            "status": "finished",
            "finished_on": "2025-05-01",
            "rating": 4,
        },
    )


def test_csv_export(admin: Client, library: str) -> None:
    data = _setup(admin, library)
    _details(admin, library, data)

    rows = _csv(admin, library)
    header, body = rows[0], rows[1:]
    assert header[:3] == ["Názov", "Autori", "Séria"]
    assert [r[0] for r in body] == ["Malý princ", "Nočný let", "Žltá rozprávka"]
    prince = dict(zip(header, body[0], strict=True))
    assert prince["Autori"] == "Antoine de Saint-Exupéry"
    assert prince["Rok vydania"] == "1943"
    assert prince["Formáty"] == "Tlačená kniha"
    assert prince["ISBN"] == "9788055604107"
    assert prince["Vydavateľ"] == "Slovart"
    assert prince["Exempláre"] == "1"
    assert prince["Miesto"] == "Obývačka › Biely regál › Tretia"
    assert prince["Prečítal(a)"] == "Eva"

    # chosen columns in a fixed order, another language, the library filter and sort
    rows = _csv(
        admin,
        library,
        "?columns=rating&columns=title&columns=pages&lang=en&format=print_book&sort=year",
    )
    assert rows == [
        ["Title", "Pages", "Rating"],
        ["Malý princ", "96", "4"],
        ["Žltá rozprávka", "", ""],
    ]
    rows = _csv(admin, library, "?columns=title&columns=formats&lang=de&q=nocny")
    assert rows == [["Titel", "Formate"], ["Nočný let", "E-Book"]]
    rows = _csv(admin, library, "?columns=title&columns=series_position&delimiter=semicolon")
    assert rows[0] == ["Názov", "Diel"]


def test_csv_cells_are_not_formulas(admin: Client, library: str) -> None:
    _post(admin, library, "works", {"title": '=HYPERLINK("http://example.org")'})
    _post(admin, library, "works", {"title": "@SUM(1)"})
    rows = _csv(admin, library, "?columns=title")
    assert sorted(r[0] for r in rows[1:]) == ['\'=HYPERLINK("http://example.org")', "'@SUM(1)"]


def test_print_rows(admin: Client, library: str) -> None:
    data = _setup(admin, library)
    _details(admin, library, data)
    r = admin.get(_url(library, "export/works") + "?sort=title&desc=true")
    assert r.status_code == 200, r.text
    page = r.json()
    assert page["truncated"] is False
    assert [row["card"]["title"] for row in page["items"]] == [
        "Žltá rozprávka",
        "Nočný let",
        "Malý princ",
    ]
    prince = page["items"][2]
    assert prince["publishers"] == ["Slovart"]
    assert prince["pages"] == 96
    assert prince["read_by"] == ["Eva"]
    assert prince["last_read"] == "2025-05-01"
    assert prince["rating"] == 4


def test_export_access(admin: Client, library: str, outsider: Client) -> None:
    _setup(admin, library)
    for path in ("export/works.csv", "export/works"):
        assert outsider.get(_url(library, path)).status_code == 404, path
    # a list of another library cannot order the export
    own = outsider.get("/api/v1/libraries").json()[0]["id"]
    lst = _post(admin, library, "lists", {"name": "Tajný zoznam"})
    r = outsider.get(_url(own, "export/works.csv") + f"?sort=list&list={lst['id']}")
    assert r.status_code in (404, 422)
