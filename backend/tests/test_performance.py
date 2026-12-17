"""Performance with a generated library of 20 000 books (plan section 15).

Not part of the normal run (it takes a few minutes): ``uv run pytest -m perf -s``.
Books come in through the generic CSV import, so the same write path as in the
app; the invented data uses no real names. Each read is timed several times and
the median must stay under a budget; the times are printed with ``-s``.
"""

import csv
import io
import json
import random
import statistics
import time
from collections.abc import Callable
from typing import Any

import pytest

from tests.conftest import Client
from tests.test_browse import _post, _url

pytestmark = pytest.mark.perf

BOOKS = 20_000
READINGS = 2_000

FIRST = ["Anna", "Boris", "Cecília", "Dávid", "Eva", "Filip", "Gréta", "Hugo", "Ivana", "Ján"]
LAST = ["Vzorová", "Ukážka", "Príkladný", "Skúšobná", "Testovací", "Pokusný", "Modelová"]
WORDS = [
    "tichý", "potok", "záhrada", "hviezda", "les", "mesto", "noc", "ráno", "cesta", "dom",
    "more", "vietor", "kameň", "svetlo", "tieň", "hora", "rieka", "jablko", "kniha", "sen",
]  # fmt: skip
SUBJECTS = ["román", "poézia", "história", "veda", "cestopis", "detská", "fantasy", "eseje"]
LANGUAGES = ["slovenčina", "čeština", "angličtina", "nemčina"]
HEADER = ["Názov", "Autor", "Rok", "ISBN", "Vydavateľ", "Jazyk", "Žáner", "Séria", "Polica"]
TARGETS = [
    "title",
    "authors",
    "published_year",
    "isbn",
    "publisher",
    "language",
    "subjects",
    "series",
    "shelf",
]
MAPPING = {str(i): t for i, t in enumerate(TARGETS)}


def _ean(rng: random.Random) -> str:
    digits = [9, 7, 8] + [rng.randrange(10) for _ in range(9)]
    check = (10 - sum(d * (3 if i % 2 else 1) for i, d in enumerate(digits)) % 10) % 10
    return "".join(map(str, digits)) + str(check)


def _csv(rng: random.Random, shelves: list[str]) -> bytes:
    authors = [f"{rng.choice(FIRST)} {rng.choice(LAST)} {n}" for n in range(2_000)]
    series = [f"Séria {w} {n}" for n, w in enumerate(rng.choices(WORDS, k=300))]
    out = io.StringIO()
    w = csv.writer(out, delimiter=";")
    w.writerow(HEADER)
    for n in range(BOOKS):
        title = " ".join(rng.sample(WORDS, rng.randint(1, 4))).capitalize() + f" {n}"
        w.writerow(
            [
                title,
                " & ".join(rng.sample(authors, rng.choice((1, 1, 1, 2)))),
                rng.randint(1850, 2026),
                _ean(rng),
                f"Vydavateľstvo {rng.randrange(80)}",
                rng.choice(LANGUAGES),
                "; ".join(rng.sample(SUBJECTS, rng.randint(0, 2))),
                rng.choice(series) if rng.random() < 0.2 else "",
                rng.choice(shelves) if rng.random() < 0.8 else "",
            ]
        )
    return out.getvalue().encode()


def _timed(fn: Callable[[], Any], runs: int = 5) -> float:
    """Median time of a call in milliseconds (after one warm-up call)."""
    fn()
    times = []
    for _ in range(runs):
        start = time.perf_counter()
        fn()
        times.append((time.perf_counter() - start) * 1000)
    return statistics.median(times)


def test_library_with_20000_books(admin: Client, library: str) -> None:
    rng = random.Random(20_000)  # noqa: S311 - repeatable sample data, not secrets
    room = _post(admin, library, "rooms", {"name": "Obývačka"})
    paths = []
    for b in range(5):
        case = _post(admin, library, "bookcases", {"name": f"Regál {b}", "room_id": room["id"]})
        for s in range(8):
            _post(admin, library, "shelves", {"name": f"Polica {s}", "bookcase_id": case["id"]})
            paths.append(f"Obývačka / Regál {b} / Polica {s}")

    start = time.perf_counter()
    r = admin.post(
        _url(library, "import/csv"),
        files={"file": ("kniznica.csv", _csv(rng, paths), "text/csv")},
        data={"options": json.dumps({"duplicates": "import", "mapping": MAPPING})},
    )
    imported = time.perf_counter() - start
    assert r.status_code == 200, r.text
    assert r.json()["created"] == BOOKS, r.json()["errors"][:3]
    print(f"\nimport of {BOOKS} books: {imported:.1f} s")

    people = [
        _post(admin, library, "people", {"kind": "household", "name": f"Čitateľ {n}"})["id"]
        for n in range(3)
    ]
    ids = admin.get(_url(library, "browse/ids")).json()["ids"]
    for work_id in rng.sample(ids, READINGS):
        year = rng.randint(2015, 2026)
        _post(
            admin,
            library,
            "readings",
            {
                "work_id": work_id,
                "participants": [{"person_id": rng.choice(people)}],
                "status": "finished",
                "started_on": f"{year}-01-01",
                "started_precision": "year",
                "finished_on": f"{year}-12-01",
                "finished_precision": "month",
                "rating": rng.randint(1, 5),
            },
        )

    def get(path: str, **params: Any) -> Callable[[], Any]:
        def call() -> Any:
            r = admin.get(_url(library, path), params=params)
            assert r.status_code == 200, r.text
            return r

        return call

    # A book of a series, as opened from the list: its detail, its neighbours in
    # the list and the rows "more in the series" and "more by the author".
    serial = admin.get(_url(library, "browse"), params={"q": "séria", "limit": 1}).json()
    book = admin.get(_url(library, f"works/{serial['items'][0]['id']}/detail")).json()
    series_id = book["series"]["id"]
    creator_id = book["creators"][0]["id"]

    subject = json.dumps({"op": "and", "items": [{"field": "subject", "values": ["poézia"]}]})
    budget = {
        # name: (call, milliseconds)
        "first page by title": (get("browse"), 300),
        "first page by author": (get("browse", sort="author"), 400),
        "a page deep down": (get("browse", offset=15_000), 400),
        "table with details": (get("browse", details="true"), 600),
        "full-text search": (get("browse", q="tichy potok"), 300),
        "global search": (get("search", q="hviezda"), 300),
        "filter by subject": (get("browse", filter=subject), 400),
        "filter by format": (get("browse", format="ebook"), 300),
        "select all ids": (get("browse/ids"), 600),
        "author picker": (get("facets", field="creator"), 400),
        "subject picker": (get("facets", field="subject"), 400),
        "library statistics": (get("stats/library"), 2_000),
        "reading statistics": (get("stats/reading"), 1_000),
        "locations": (get("locations"), 300),
        "book detail": (get(f"works/{book['work']['id']}/detail"), 100),
        "neighbours in the list": (get("browse", offset=9_999, limit=3), 100),
        "more in the series": (get("browse", series_id=series_id, sort="year", limit=60), 100),
        "more by the author": (get("browse", creator_id=creator_id, sort="year", limit=60), 100),
    }
    slow = []
    for name, (call, limit) in budget.items():
        ms = _timed(call)
        print(f"{name:<24} {ms:8.1f} ms  (budget {limit} ms)")
        if ms > limit:
            slow.append(f"{name}: {ms:.0f} ms > {limit} ms")
    assert not slow, slow
