"""Bibliographic data read from Obálky knih records (invented books)."""

from typing import Any

import httpx
import pytest

from polica.metadata.citation import Bibliography, bibliography
from tests.conftest import Client, FakeUpstream

ISBN = "9788055604107"
CITATION = (
    "NOVÁKOVÁ, Jana.  <i>Tichý prístav: príbeh jedného leta. </i>Překlad Peter VZOROVÝ. "
    "Prvé vydanie. [Bratislava]: Vzorové vydavateľstvo, 2021. 239 stran. Edícia, 21. zväzok."
)


@pytest.mark.parametrize(
    ("record", "expected"),
    [
        (
            {"bib_title": "Tichý prístav : príbeh jedného leta", "csn_iso_690": CITATION},
            Bibliography(
                "Tichý prístav",
                "príbeh jedného leta",
                ["Jana Nováková"],
                "Vzorové vydavateľstvo",
                2021,
                239,
            ),
        ),
        (  # two authors, the subtitle only in the citation, other punctuation
            {
                "bib_title": "Rozhovory",
                "csn_iso_690": "VZOR, Ján a Eva D'ARC-MALÁ. <i>Rozhovory: o knihách. </i>Vyd. 1. "
                "Praha: Vzor, a.s., c2015, 246 s. ISBN 978-80-556-0410-7.",
            },
            Bibliography(
                "Rozhovory", "o knihách", ["Ján Vzor", "Eva D'Arc-Malá"], "Vzor, a.s.", 2015, 246
            ),
        ),
        (  # initials and a particle
            {"csn_iso_690": "DE VZOR, A. B. <i>Maják. </i>Brno: Host, [1999]. ISBN 1."},
            Bibliography("Maják", None, ["A. B. de Vzor"], "Host", 1999, None),
        ),
        (  # no citation
            {"bib_title": "Mil&#253; dom", "bib_author": "Lucia Vzorov&#225;", "bib_year": "2022"},
            Bibliography("Milý dom", None, ["Lucia Vzorová"], None, 2022, None),
        ),
        (
            {"bib_title": "Dom", "bib_author": "Vzor, Ján, 1900-1944"},
            Bibliography("Dom", None, ["Ján Vzor"]),
        ),
        (  # an institution is not a person
            {"csn_iso_690": "<i>Atlas. </i>Praha: Mapy, 2001. 21. svazek"},
            Bibliography("Atlas", None, [], "Mapy", 2001, None),
        ),
        ({"bib_title": None, "csn_iso_690": 5}, Bibliography()),
        ({"csn_iso_690": "a: " * 5000}, Bibliography()),
    ],
)
def test_bibliography(record: dict[str, Any], expected: Bibliography) -> None:
    assert bibliography(record) == expected


def test_book_known_only_to_obalky_knih(
    admin: Client, library: str, upstream: FakeUpstream
) -> None:
    record = {
        "bibinfo": {"isbn": ISBN},
        "bib_title": "Tichý prístav : príbeh jedného leta",
        "csn_iso_690": CITATION,
    }
    upstream.add("cache.obalkyknih.cz/api/books", lambda r: httpx.Response(200, json=[record]))
    meta = admin.get(f"/api/v1/libraries/{library}/metadata/isbn/{ISBN}").json()
    assert (meta["title"], meta["subtitle"]) == ("Tichý prístav", "príbeh jedného leta")
    assert meta["authors"] == ["Jana Nováková"]
    assert (meta["publisher"], meta["published_year"]) == ("Vzorové vydavateľstvo", 2021)
    assert meta["page_count"] == 239
