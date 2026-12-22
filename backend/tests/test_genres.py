"""The fixed list of genres: recognizing them, filters, statistics, filling them in."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from polica import genres
from tests.conftest import Client, FakeUpstream, invite_and_register
from tests.test_csv_import import sse

ISBN_A = "9788000000022"
ISBN_B = "9788000000039"
MESSAGES = Path(__file__).resolve().parents[2] / "frontend" / "messages"


def _url(library: str, path: str) -> str:
    return f"/api/v1/libraries/{library}/{path}"


def _add(c: Client, library: str, title: str, isbn: str | None = None, **work: Any) -> str:
    edition = {"format": "print_book"} | ({"isbn": isbn} if isbn else {})
    r = c.post(_url(library, "books"), json={"work": {"title": title, **work}, "edition": edition})
    assert r.status_code == 201, r.text
    return r.json()["work_id"]  # type: ignore[no-any-return]


@pytest.mark.parametrize(
    ("names", "found", "topics"),
    [
        (["Fiction / Mystery & Detective / General"], ["crime"], []),
        (["Detective and mystery stories", "London (England), fiction"], ["crime"],
         ["London (England), fiction"]),
        (["Science fiction", "Mars (Planet)"], ["scifi"], ["Mars (Planet)"]),
        (["Biography & Autobiography"], ["biography"], []),
        (["Social Science"], ["politics"], []),
        (["Natural history"], ["nature"], []),
        (["Historické romány"], ["historical"], []),
        (["Dom, záhrada a hobby"], ["home_garden"], []),
        (["Fathers-in-law", "Romania"], [], ["Fathers-in-law", "Romania"]),
        # a novel about history is not a history book, "fiction" says nothing next to a genre
        (["Fiction", "Love stories", "History"], ["romance"], []),
        (["Fiction", "Accessible book"], ["fiction"], []),
        ([], [], []),
    ],
)  # fmt: skip
def test_names_from_catalogues(names: list[str], found: list[str], topics: list[str]) -> None:
    assert genres.sort_out(names) == (found, topics)


def test_every_genre_has_a_name_in_every_language() -> None:
    for lang, labels in genres.LABELS.items():
        assert set(labels) == set(genres.CODES), lang
        assert len(set(labels.values())) == len(labels), lang
        shown = json.loads((MESSAGES / f"{lang}.json").read_text(encoding="utf-8"))
        assert {c: shown.get(f"genre_{c}") for c in genres.CODES} == labels, lang
        for code, label in labels.items():
            assert genres.sort_out([label]) == ([code], []), label


def test_genres_of_a_work(admin: Client, library: str) -> None:
    a = _add(admin, library, "Vražda v knižnici", genres=["crime", "humor"], subjects=["Vianoce"])
    b = _add(admin, library, "Chlieb", genres=["cooking"])
    c = _add(admin, library, "Bez žánru")
    work = admin.get(_url(library, f"works/{a}")).json()
    assert (work["genres"], work["subjects"]) == (["crime", "humor"], ["Vianoce"])
    bad = admin.patch(_url(library, f"works/{a}"), json={"genres": ["krimi"]})
    assert bad.status_code == 422

    def titles(**params: Any) -> list[str]:
        r = admin.get(_url(library, "browse"), params=params)
        assert r.status_code == 200, r.text
        return [w["title"] for w in r.json()["items"]]

    def by_genre(values: list[str], negate: bool = False) -> list[str]:
        node = {"field": "genre", "values": values, "negate": negate}
        return titles(filter=json.dumps({"op": "and", "items": [node]}))

    assert by_genre(["crime", "cooking"]) == ["Chlieb", "Vražda v knižnici"]
    assert by_genre([], negate=True) == ["Bez žánru"]
    assert titles(q="detektívky") == ["Vražda v knižnici"]  # found by name, in any language
    assert titles(q="cocina") == ["Chlieb"]

    facets = admin.get(_url(library, "facets"), params={"field": "genre", "q": "vareni"}).json()
    assert [(f["value"], f["count"]) for f in facets] == [("cooking", 1)]
    stats = admin.get(_url(library, "stats/library")).json()
    assert {g["key"]: g["count"] for g in stats["genres"]} == {"crime": 1, "humor": 1, "cooking": 1}

    csv = admin.get(
        _url(library, "export/works.csv"),
        params=[("columns", "title"), ("columns", "genres"), ("lang", "de")],
    ).text
    assert "Vražda v knižnici,Krimis; Humor" in csv

    fields = {"add_genres": ["travel"], "remove_genres": ["cooking"]}
    r = admin.post(
        _url(library, "bulk"), json={"work_ids": [b, c], "action": "set", "fields": fields}
    )
    assert r.status_code == 200, r.text
    assert admin.get(_url(library, f"works/{b}")).json()["genres"] == ["travel"]
    history = admin.get(_url(library, "history")).json()
    group = history["items"][0]["group_id"] if "items" in history else history[0]["group_id"]
    assert admin.post(_url(library, f"history/{group}/revert")).status_code == 200
    assert admin.get(_url(library, f"works/{b}")).json()["genres"] == ["cooking"]


def _google(upstream: FakeUpstream, isbn: str, categories: list[str]) -> None:
    info = {
        "title": "Kniha",
        "categories": categories,
        "industryIdentifiers": [{"type": "ISBN_13", "identifier": isbn}],
    }
    upstream.json(f"isbn%3A{isbn}", {"items": [{"id": isbn, "volumeInfo": info}]})
    upstream.json(f"isbn:{isbn}", {"items": [{"id": isbn, "volumeInfo": info}]})


def test_lookup_sorts_out_genres(admin: Client, library: str, upstream: FakeUpstream) -> None:
    _google(upstream, ISBN_A, ["Fiction / Horror", "Haunted houses"])
    meta = admin.get(_url(library, f"metadata/isbn/{ISBN_A}")).json()
    assert (meta["genres"], meta["subjects"]) == (["horror"], ["Haunted houses"])


def test_fill_in_genres(
    admin: Client,
    library: str,
    upstream: FakeUpstream,
    outsider: Client,
    client_factory: Callable[[], Client],
) -> None:
    _google(upstream, ISBN_A, ["Cooking"])
    looked_up = _add(admin, library, "Koláče", ISBN_A)
    unknown = _add(admin, library, "Neznáma", ISBN_B)
    own = _add(admin, library, "Draci", subjects=["fantasy literatúra", "Fantasy"])
    kept = _add(admin, library, "Moja voľba", ISBN_A, genres=["poetry"])

    viewer = invite_and_register(admin, client_factory(), library, "viewer", "v@example.org")
    for c, status in ((outsider, 404), (viewer, 403)):
        assert c.post(_url(library, "enrich/genres"), json={}).status_code == status

    r = admin.post(_url(library, "enrich/genres"), json={}, headers={"accept": "text/event-stream"})
    kind, result = sse(r.text)[-1]
    assert kind == "result"
    assert (result["checked"], result["updated"], result["missing"]) == (3, 2, 1)

    def genres_of(work: str) -> Any:
        return admin.get(_url(library, f"works/{work}")).json()["genres"]

    assert [genres_of(w) for w in (looked_up, unknown, own, kept)] == [
        ["cooking"],
        [],
        ["fantasy"],
        ["poetry"],
    ]
    assert admin.post(_url(library, f"history/{result['group_id']}/revert")).status_code == 200
    assert genres_of(looked_up) == []
