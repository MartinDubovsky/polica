"""Milestone M3: full-text search, filter trees, lists, views, global search, bulk edit."""

import json
from collections.abc import Callable
from typing import Any

from tests.conftest import Client, invite_and_register
from tests.test_browse import _book, _post, _setup, _url


def _browse(c: Client, library: str, **params: Any) -> list[str]:
    if "filter" in params:
        params["filter"] = json.dumps(params["filter"])
    r = c.get(_url(library, "browse"), params=params)
    assert r.status_code == 200, r.text
    return [w["title"] for w in r.json()["items"]]


def _member(
    admin: Client, factory: Callable[[], Client], library: str, role: str, email: str
) -> Client:
    return invite_and_register(admin, factory(), library, role, email)


def test_full_text_search_ignores_diacritics_and_follows_renames(
    admin: Client, library: str
) -> None:
    data = _setup(admin, library)
    assert _browse(admin, library, q="lubica") == ["Žltá rozprávka"]
    assert _browse(admin, library, q="ZLTA rozpr") == ["Žltá rozprávka"]
    assert _browse(admin, library, q="exupery") == ["Malý princ", "Nočný let"]

    # renaming the author re-indexes their works
    creator = admin.get(_url(library, "creators/lookup"), params={"name": "Ľubica Bystrá"}).json()
    r = admin.patch(
        _url(library, f"creators/{creator['id']}"),
        json={"name": "Ľubica Rýchla", "version": creator["version"]},
    )
    assert r.status_code == 200, r.text
    assert _browse(admin, library, q="bystra") == []
    assert _browse(admin, library, q="rychla") == ["Žltá rozprávka"]

    # edition details and subjects are searchable; trashed works are not
    edition = _post(
        admin,
        library,
        "editions",
        {"format": "print_book", "work_ids": [data["night"]["id"]], "publisher": "Slovart"},
    )
    assert edition["publisher"] == "Slovart"
    assert _browse(admin, library, q="slovart") == ["Nočný let"]
    r = admin.delete(_url(library, f"works/{data['night']['id']}"), params={"cascade": True})
    assert r.status_code == 204
    assert _browse(admin, library, q="slovart") == []
    assert _browse(admin, library, q="9788055604107") == ["Malý princ"]


def test_filter_tree_and_or_not(admin: Client, library: str) -> None:
    data = _setup(admin, library)
    shelf = data["shelf"]["id"]
    any_of = {
        "op": "or",
        "items": [
            {"field": "format", "values": ["ebook"]},
            {"field": "shelf", "values": [shelf]},
        ],
    }
    assert _browse(admin, library, filter=any_of) == ["Malý princ", "Nočný let"]
    assert _browse(admin, library, filter={**any_of, "negate": True}) == ["Žltá rozprávka"]
    years = {"op": "and", "items": [{"field": "year", "values": [1935, None]}]}
    assert _browse(admin, library, filter=years) == ["Malý princ"]
    not_ebook = {"op": "and", "items": [{"field": "format", "values": ["ebook"], "negate": True}]}
    assert _browse(admin, library, filter=not_ebook) == ["Malý princ", "Žltá rozprávka"]
    # filters combine with the quick query parameters (AND)
    assert _browse(admin, library, filter=not_ebook, q="princ") == ["Malý princ"]

    for bad in ({"op": "xor"}, {"items": [{"field": "nope"}]}, "[1"):
        r = admin.get(
            _url(library, "browse"),
            params={"filter": bad if isinstance(bad, str) else json.dumps(bad)},
        )
        assert r.status_code == 422, bad
    deep: dict[str, Any] = {"field": "has_copy"}
    for _ in range(7):
        deep = {"op": "and", "items": [deep]}
    assert (
        admin.get(_url(library, "browse"), params={"filter": json.dumps(deep)}).status_code == 422
    )


def test_lists_shared_personal_and_order(
    admin: Client, library: str, client_factory: Callable[[], Client]
) -> None:
    data = _setup(admin, library)
    prince, night, tale = (data[k]["id"] for k in ("prince", "night", "tale"))
    viewer = _member(admin, client_factory, library, "viewer", "citatel@example.org")
    editor = _member(admin, client_factory, library, "editor", "editor@example.org")

    shared = _post(admin, library, "lists", {"name": "Na leto", "work_ids": [tale, prince]})
    assert shared["personal"] is False
    # a viewer may keep personal lists but not create shared ones
    assert viewer.post(_url(library, "lists"), json={"name": "Spoločný"}).status_code == 403
    mine = _post(viewer, library, "lists", {"name": "Moje", "personal": True})
    r = viewer.post(_url(library, f"lists/{mine['id']}/works"), json={"add": [night, prince]})
    assert r.status_code == 200, r.text
    assert r.json()["work_ids"] == [night, prince]

    # personal lists are invisible to others, also through filters and history
    assert editor.get(_url(library, f"lists/{mine['id']}")).status_code == 404
    names = [x["name"] for x in editor.get(_url(library, "lists")).json()["items"]]
    assert names == ["Na leto"]
    assert _browse(editor, library, list=[mine["id"]]) == []
    assert _browse(viewer, library, list=[mine["id"]]) == ["Malý princ", "Nočný let"]
    hist = editor.get(_url(library, "history"), params={"entity_type": "list"}).json()
    assert {h["entity_id"] for h in hist} == {shared["id"]}
    assert (
        editor.post(_url(library, f"lists/{mine['id']}/works"), json={"add": [tale]}).status_code
        == 404
    )

    # list order, AND across lists, OR / NOT through the tree
    assert _browse(admin, library, list=[shared["id"]], sort="list") == [
        "Žltá rozprávka",
        "Malý princ",
    ]
    assert _browse(viewer, library, list=[shared["id"], mine["id"]]) == ["Malý princ"]
    either = {
        "op": "or",
        "items": [
            {"field": "list", "values": [shared["id"]]},
            {"field": "list", "values": [mine["id"]]},
        ],
    }
    assert len(_browse(viewer, library, filter=either)) == 3
    not_on = {"op": "and", "items": [{"field": "list", "values": [shared["id"]], "negate": True}]}
    assert _browse(viewer, library, filter=not_on) == ["Nočný let"]

    detail = viewer.get(_url(library, f"works/{prince}/detail")).json()
    assert {x["name"] for x in detail["lists"]} == {"Na leto", "Moje"}
    assert [
        x["name"] for x in editor.get(_url(library, f"works/{prince}/detail")).json()["lists"]
    ] == ["Na leto"]

    # unknown works are rejected; works deleted later stay on the list and come back
    r = admin.post(_url(library, f"lists/{shared['id']}/works"), json={"add": [data["room"]["id"]]})
    assert r.status_code == 422
    assert admin.delete(_url(library, f"works/{tale}"), params={"cascade": True}).status_code == 204
    assert _browse(admin, library, list=[shared["id"]], sort="list") == ["Malý princ"]
    r = admin.post(_url(library, f"lists/{shared['id']}/works"), json={"add": [night]})
    assert r.status_code == 200, r.text
    assert r.json()["work_ids"] == [tale, prince, night]


def test_views(admin: Client, library: str, client_factory: Callable[[], Client]) -> None:
    viewer = _member(admin, client_factory, library, "viewer", "citatel@example.org")
    flt = {"op": "and", "items": [{"field": "format", "values": ["ebook"]}]}
    view = _post(
        viewer,
        library,
        "views",
        {"name": "E-knihy", "filter": flt, "mode": "table", "columns": ["title", "authors"]},
    )
    assert view["personal"] is True
    assert view["filter"]["items"][0]["values"] == ["ebook"]
    assert admin.get(_url(library, "views")).json()["items"] == []
    shared = {"name": "Všetci", "personal": False}
    assert viewer.post(_url(library, "views"), json=shared).status_code == 403
    assert admin.post(_url(library, "views"), json=shared).status_code == 201
    bad = {"name": "Zlý", "filter": {"op": "and", "items": [{"field": "nope"}]}}
    assert viewer.post(_url(library, "views"), json=bad).status_code == 422


def test_global_search(admin: Client, library: str) -> None:
    _setup(admin, library)
    _post(admin, library, "series", {"name": "Príbehy z lesa"})
    _post(admin, library, "lists", {"name": "Nočné čítanie"})
    r = admin.get(_url(library, "search"), params={"q": "noc"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert [w["title"] for w in body["works"]] == ["Nočný let"]
    assert [x["name"] for x in body["lists"]] == ["Nočné čítanie"]
    body = admin.get(_url(library, "search"), params={"q": "exup"}).json()
    assert [c["name"] for c in body["creators"]] == ["Antoine de Saint-Exupéry"]
    assert body["work_total"] == 2
    body = admin.get(_url(library, "search"), params={"q": "obyvacka tretia"}).json()
    assert [(s["name"], s["detail"]) for s in body["shelves"]] == [
        ("Tretia", "Obývačka › Biely regál")
    ]
    assert [
        s["name"] for s in admin.get(_url(library, "search"), params={"q": "lesa"}).json()["series"]
    ] == ["Príbehy z lesa"]


def test_facets(admin: Client, library: str) -> None:
    data = _setup(admin, library)

    def facets(**params: Any) -> list[tuple[str, int]]:
        r = admin.get(_url(library, "facets"), params=params)
        assert r.status_code == 200, r.text
        return [(f["label"], f["count"]) for f in r.json()]

    assert facets(field="creator", q="exupery") == [("Antoine de Saint-Exupéry", 2)]
    admin.post(
        _url(library, "bulk"),
        json={
            "work_ids": [data["prince"]["id"]],
            "action": "set",
            "fields": {"add_subjects": ["Rozprávky", "Klasika"]},
        },
    )
    assert facets(field="subject") == [("Klasika", 1), ("Rozprávky", 1)]
    assert facets(field="subject", q="rozpr") == [("Rozprávky", 1)]
    assert facets(field="subject", value=["Klasika"]) == [("Klasika", 1)]
    r = admin.get(_url(library, "facets"), params={"field": "title"})
    assert r.status_code == 422


def test_bulk_actions_and_undo(admin: Client, library: str) -> None:
    data = _setup(admin, library)
    ids = [data["prince"]["id"], data["tale"]["id"]]
    lst = _post(admin, library, "lists", {"name": "Vybrané"})

    def bulk(body: dict[str, Any]) -> dict[str, Any]:
        r = admin.post(_url(library, "bulk"), json={"work_ids": ids, **body})
        assert r.status_code == 200, r.text
        return dict(r.json())

    assert bulk({"action": "add_to_list", "list_id": lst["id"]})["changed"] == 2
    assert _browse(admin, library, list=[lst["id"]]) == ["Malý princ", "Žltá rozprávka"]

    assert bulk({"action": "move", "shelf_id": None})["changed"] == 1  # only the prince was placed
    assert _browse(admin, library, unplaced=True) == ["Malý princ", "Žltá rozprávka"]
    moved = bulk({"action": "move", "shelf_id": data["shelf"]["id"]})
    assert moved["changed"] == 2
    assert _browse(admin, library, shelf_id=data["shelf"]["id"]) == ["Malý princ", "Žltá rozprávka"]

    bulk({"action": "set", "fields": {"audience": "children", "add_subjects": ["Rozprávky"]}})
    kids = {"op": "and", "items": [{"field": "subject", "values": ["Rozprávky"]}]}
    assert _browse(admin, library, filter=kids, audience="children") == [
        "Malý princ",
        "Žltá rozprávka",
    ]

    trashed = bulk({"action": "trash"})
    assert _browse(admin, library) == ["Nočný let"]
    r = admin.post(_url(library, f"history/{trashed['group_id']}/revert"))
    assert r.status_code == 200, r.text
    assert len(_browse(admin, library)) == 3

    # undo of a move brings the copies back where they were
    r = admin.post(_url(library, f"history/{moved['group_id']}/revert"))
    assert r.status_code == 200, r.text
    assert _browse(admin, library, unplaced=True) == ["Malý princ", "Žltá rozprávka"]

    r = admin.post(_url(library, "bulk"), json={"work_ids": ids, "action": "add_to_list"})
    assert r.status_code == 422


def test_m3_idor(
    admin: Client, library: str, outsider: Client, client_factory: Callable[[], Client]
) -> None:
    data = _setup(admin, library)
    lst = _post(admin, library, "lists", {"name": "Tajný"})
    view = _post(admin, library, "views", {"name": "Môj"})
    work = data["prince"]["id"]
    assert outsider.get(_url(library, "search"), params={"q": "princ"}).status_code == 404
    r = outsider.get(_url(library, "facets"), params={"field": "creator"})
    assert r.status_code == 404
    assert outsider.get(_url(library, f"lists/{lst['id']}")).status_code == 404
    assert outsider.get(_url(library, f"views/{view['id']}")).status_code == 404
    r = outsider.post(_url(library, "bulk"), json={"work_ids": [work], "action": "trash"})
    assert r.status_code == 404
    r = outsider.post(_url(library, f"lists/{lst['id']}/works"), json={"add": [work]})
    assert r.status_code == 404

    own = outsider.get("/api/v1/libraries").json()[0]["id"]
    own_list = _post(outsider, own, "lists", {"name": "Môj zoznam"})
    # works and lists of another library cannot be used from one's own library
    r = outsider.post(_url(own, f"lists/{own_list['id']}/works"), json={"add": [work]})
    assert r.status_code == 422
    r = outsider.post(_url(own, "bulk"), json={"work_ids": [work], "action": "trash"})
    assert r.status_code == 422
    assert _browse(outsider, own, list=[lst["id"]]) == []
    assert outsider.get(_url(own, "search"), params={"q": "princ"}).json()["works"] == []
    assert outsider.get(_url(own, "facets"), params={"field": "creator"}).json() == []
    other = _book(
        outsider, own, "Cudzia kniha", _post(outsider, own, "creators", {"name": "X"})["id"]
    )
    assert _browse(admin, library, q="cudzia") == []
    assert other["title"] == "Cudzia kniha"
