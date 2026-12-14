"""Statistics of the library and of its readers, the MCP tool and access control."""

from datetime import date, timedelta
from typing import Any

from fastapi.testclient import TestClient

from tests.conftest import Client
from tests.test_browse import _post, _setup, _url
from tests.test_mcp import connect


def _stats(c: Client, library: str, path: str, query: str = "") -> dict[str, Any]:
    r = c.get(_url(library, f"stats/{path}") + query)
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


def _counts(rows: list[dict[str, Any]], by: str = "key") -> dict[Any, int]:
    return {row[by]: row["count"] for row in rows}


def _people(c: Client, library: str) -> tuple[str, str]:
    eva = _post(c, library, "people", {"kind": "household", "name": "Eva"})
    kubko = _post(c, library, "people", {"kind": "household", "name": "Kubko"})
    return eva["id"], kubko["id"]


def _reading(c: Client, library: str, work: str, person: str, **data: Any) -> dict[str, Any]:
    body = {"work_id": work, "participants": [{"person_id": person}], **data}
    return _post(c, library, "readings", body)


def test_library_stats(admin: Client, library: str) -> None:
    data = _setup(admin, library)
    # pages and a genre for the printed book; the ebook has no pages that count
    detail = admin.get(_url(library, f"works/{data['prince']['id']}/detail")).json()
    edition = detail["editions"][0]
    r = admin.patch(
        _url(library, f"editions/{edition['id']}"),
        json={"version": edition["version"], "page_count": 96, "language": "sk"},
    )
    assert r.status_code == 200, r.text
    work = detail["work"]
    r = admin.patch(
        _url(library, f"works/{work['id']}"),
        json={"version": work["version"], "subjects": ["rozprávka"], "audience": "children"},
    )
    assert r.status_code == 200, r.text
    eva, _ = _people(admin, library)
    item = detail["items"][0]
    today = date.today()
    _post(
        admin,
        library,
        "loans",
        {
            "item_id": item["id"],
            "direction": "out",
            "person_id": eva,
            "lent_on": str(today - timedelta(days=20)),
            "due_on": str(today - timedelta(days=1)),
        },
    )

    s = _stats(admin, library, "library")
    assert (s["works"], s["editions"], s["creators"]) == (3, 3, 2)
    assert (s["physical_items"], s["digital_items"]) == (2, 1)
    assert s["pages"] == 96
    assert _counts(s["formats"]) == {"print_book": 2, "ebook": 1}
    assert _counts(s["languages"]) == {"sk": 1, None: 2}
    assert _counts(s["audiences"]) == {"children": 1, None: 2}
    assert _counts(s["subjects"]) == {"rozprávka": 1}
    assert _counts(s["authors"], "label") == {"Antoine de Saint-Exupéry": 2, "Ľubica Bystrá": 1}
    assert _counts(s["rooms"], "label") == {"Obývačka": 1, None: 1}  # one copy is not placed
    assert _counts(s["decades"]) == {"1930": 1, "1940": 1}
    assert _counts(s["added"]) == {today.strftime("%Y-%m"): 3}
    assert s["loans"]["active_out"] == 1
    assert s["loans"]["overdue"] == 1
    assert _counts(s["loans"]["lent_per_year"]) == {str((today - timedelta(days=20)).year): 1}

    # the same filter as the library: only Exupéry's ebook
    s = _stats(admin, library, "library", "?format=ebook")
    assert (s["works"], s["digital_items"], s["physical_items"]) == (1, 1, 0)
    assert s["loans"]["active_out"] == 0
    s = _stats(admin, library, "library", "?q=bystra")
    assert _counts(s["authors"], "label") == {"Ľubica Bystrá": 1}


def test_reading_stats(admin: Client, library: str) -> None:
    data = _setup(admin, library)
    prince, night, tale = (data[k]["id"] for k in ("prince", "night", "tale"))
    detail = admin.get(_url(library, f"works/{prince}/detail")).json()
    edition = detail["editions"][0]
    admin.patch(
        _url(library, f"editions/{edition['id']}"),
        json={"version": edition["version"], "page_count": 96},
    )
    eva, kubko = _people(admin, library)

    _reading(admin, library, prince, eva, status="finished", finished_on="2025-03-10", rating=5)
    _reading(admin, library, night, eva, status="finished", finished_on="2025-03-28", rating=3)
    _reading(
        admin,
        library,
        tale,
        eva,
        status="finished",
        finished_on="2025-06-01",
        finished_precision="year",
    )
    _reading(admin, library, prince, kubko, status="finished", finished_on="2024-11-02")
    _reading(admin, library, tale, kubko, status="abandoned", finished_on="2025-01-05")
    _reading(admin, library, night, kubko, started_on=str(date.today()))

    s = _stats(admin, library, "reading")
    assert _counts(s["years"]) == {"2024": 1, "2025": 3}
    assert s["finished"] == 4
    assert s["pages"] == 96 * 2  # the ebook-only and the unknown-length books count 0
    assert s["average_rating"] == 4
    people = {p["name"]: p for p in s["people"]}
    assert people["Eva"]["finished"] == 3
    assert people["Eva"]["average_rating"] == 4
    assert people["Kubko"]["finished"] == 1
    assert people["Kubko"]["abandoned"] == 1
    assert people["Kubko"]["reading"] == 1
    assert _counts(s["authors"], "label") == {"Antoine de Saint-Exupéry": 3, "Ľubica Bystrá": 1}

    # one year: per month, a reading known only by its year has no month
    s = _stats(admin, library, "reading", "?year=2025")
    assert s["finished"] == 3
    eva_stats = next(p for p in s["people"] if p["name"] == "Eva")
    assert eva_stats["months"][2] == 2
    assert eva_stats["unknown_month"] == 1
    assert eva_stats["pages"] == 96
    assert _counts(s["years"]) == {"2024": 1, "2025": 3}  # the picker still has every year

    # one person; and the library filter applies to the read works
    s = _stats(admin, library, "reading", f"?person={kubko}")
    assert [p["name"] for p in s["people"]] == ["Kubko"]
    assert s["finished"] == 1
    s = _stats(admin, library, "reading", "?q=bystra")
    assert s["finished"] == 1
    assert s["pages"] == 0


def test_stats_access_and_mcp(
    http: TestClient, admin: Client, library: str, outsider: Client
) -> None:
    data = _setup(admin, library)
    eva, _ = _people(admin, library)
    _reading(admin, library, data["prince"]["id"], eva, status="finished", finished_on="2025-01-02")

    for path in ("stats/library", "stats/reading"):
        assert outsider.get(_url(library, path)).status_code == 404, path
    # another library's people do not leak into the numbers
    own = outsider.get("/api/v1/libraries").json()[0]["id"]
    assert _stats(outsider, own, "reading", f"?person={eva}")["people"] == []
    assert _stats(outsider, own, "library")["works"] == 0

    mcp = connect(http, admin, library)
    out = mcp.call("get_statistics", year=2025)
    assert out["library"]["works"] == 3
    assert out["reading"]["finished"] == 1
    assert out["reading"]["people"][0]["name"] == "Eva"
    out = mcp.call("get_statistics", query="nocny")
    assert out["library"]["works"] == 1
    assert out["reading"]["finished"] == 0
