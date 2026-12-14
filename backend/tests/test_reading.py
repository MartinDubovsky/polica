"""Milestone M4: readings, loans, reminders and the iCal calendar."""

import json
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any

from tests.conftest import Client, invite_and_register
from tests.test_browse import _post, _setup, _url


def _people(c: Client, library: str) -> dict[str, Any]:
    return {
        "eva": _post(c, library, "people", {"kind": "household", "name": "Eva Vzorová"}),
        "kubko": _post(c, library, "people", {"kind": "household", "name": "Kubko"}),
        "fero": _post(c, library, "people", {"kind": "contact", "name": "Fero Sused"}),
    }


def _item(c: Client, library: str, work_id: str) -> dict[str, Any]:
    items: list[dict[str, Any]] = c.get(_url(library, f"works/{work_id}/detail")).json()["items"]
    return items[0]


def _titles(c: Client, library: str, tree: dict[str, Any]) -> list[str]:
    r = c.get(_url(library, "browse"), params={"filter": json.dumps(tree)})
    assert r.status_code == 200, r.text
    return [w["title"] for w in r.json()["items"]]


def test_readings_dates_participants_and_filters(admin: Client, library: str) -> None:
    data = _setup(admin, library)
    p = _people(admin, library)
    prince, tale = data["prince"]["id"], data["tale"]["id"]

    # reading together with a child, finished, rated
    r = admin.post(
        _url(library, "readings"),
        json={
            "work_id": tale,
            "participants": [
                {"person_id": p["eva"]["id"], "role": "read_aloud"},
                {"person_id": p["kubko"]["id"], "role": "listener"},
            ],
            "status": "finished",
            "started_on": "2026-03-02",
            "finished_on": "2026-03-20",
            "rating": 5,
        },
    )
    assert r.status_code == 201, r.text
    together = r.json()
    assert [x["role"] for x in together["participants"]] == ["read_aloud", "listener"]

    # an old record known only by year is stored as 1 January
    old = _post(
        admin,
        library,
        "readings",
        {
            "work_id": prince,
            "participants": [{"person_id": p["eva"]["id"]}],
            "status": "finished",
            "finished_on": "2001-07-15",
            "finished_precision": "year",
        },
    )
    assert old["finished_on"] == "2001-01-01"
    current = _post(
        admin,
        library,
        "readings",
        {
            "work_id": prince,
            "participants": [{"person_id": p["kubko"]["id"]}],
            "started_on": str(date.today() - timedelta(days=3)),
            "progress_page": 40,
        },
    )
    assert current["status"] == "reading"

    # invalid: finished before started, unknown person, no participant, rating 6
    base = {"work_id": prince, "participants": [{"person_id": p["eva"]["id"]}]}
    for bad in (
        {**base, "started_on": "2026-05-02", "finished_on": "2026-05-01"},
        {**base, "participants": [{"person_id": data["room"]["id"]}]},
        {**base, "participants": []},
        {**base, "rating": 6},
    ):
        assert admin.post(_url(library, "readings"), json=bad).status_code == 422, bad

    # filters over readings
    eva, kubko = p["eva"]["id"], p["kubko"]["id"]
    one = lambda **c: {"op": "and", "items": [c]}  # noqa: E731
    assert _titles(admin, library, one(field="read_by", values=[kubko])) == ["Žltá rozprávka"]
    assert _titles(admin, library, one(field="reading_by", values=[kubko])) == ["Malý princ"]
    assert _titles(admin, library, one(field="read_by", values=[eva])) == [
        "Malý princ",
        "Žltá rozprávka",
    ]
    assert _titles(admin, library, one(field="reader", values=[eva], negate=True)) == ["Nočný let"]
    assert _titles(admin, library, one(field="rating", values=[4, None])) == ["Žltá rozprávka"]
    assert _titles(admin, library, one(field="read_status", values=["reading"])) == ["Malý princ"]

    # overview for the calendar: period overlap, people, work filter
    def overview(**params: Any) -> list[str]:
        r = admin.get(_url(library, "readings/overview"), params=params)
        assert r.status_code == 200, r.text
        return [x["work"]["title"] for x in r.json()]

    assert overview(start="2026-03-01", end="2026-03-31") == ["Žltá rozprávka"]
    assert overview(start="2001-01-01", end="2001-12-31") == ["Malý princ"]
    assert overview(start=str(date.today()), end=str(date.today())) == ["Malý princ"]
    assert overview(person_id=[kubko]) == ["Malý princ", "Žltá rozprávka"]
    kids = {"op": "and", "items": [{"field": "q", "values": ["zlta"]}]}
    assert overview(filter=json.dumps(kids)) == ["Žltá rozprávka"]

    # the book page lists its readings; a person with readings cannot be deleted
    detail = admin.get(_url(library, f"works/{prince}/detail")).json()
    assert len(detail["readings"]) == 2
    r = admin.delete(_url(library, f"people/{kubko}"))
    assert r.status_code == 409

    # trashing the work takes its readings along, restoring brings them back
    w = admin.get(_url(library, f"works/{tale}")).json()
    r = admin.delete(
        _url(library, f"works/{tale}"), params={"cascade": True, "version": w["version"]}
    )
    assert r.status_code == 204
    assert overview(start="2026-03-01", end="2026-03-31") == []
    assert admin.get(_url(library, f"readings/{together['id']}")).json()["deleted_at"] is not None
    # restoring the whole operation (as the trash does) brings them back
    deleted = admin.get(_url(library, "history"), params={"entity_id": tale}).json()[0]
    assert deleted["action"] == "delete"
    assert admin.post(_url(library, f"history/{deleted['group_id']}/revert")).status_code == 200
    assert overview(start="2026-03-01", end="2026-03-31") == ["Žltá rozprávka"]


def test_loans_reminders_and_history(admin: Client, library: str) -> None:
    data = _setup(admin, library)
    p = _people(admin, library)
    item = _item(admin, library, data["prince"]["id"])
    today = date.today()

    loan = _post(
        admin,
        library,
        "loans",
        {
            "item_id": item["id"],
            "direction": "out",
            "person_id": p["fero"]["id"],
            "lent_on": str(today - timedelta(days=30)),
            "due_on": str(today - timedelta(days=2)),
        },
    )
    # one open loan per copy; dates must not precede the loan
    r = admin.post(
        _url(library, "loans"),
        json={
            "item_id": item["id"],
            "direction": "out",
            "person_id": p["eva"]["id"],
            "lent_on": str(today),
        },
    )
    assert r.status_code == 422
    r = admin.patch(
        _url(library, f"loans/{loan['id']}"),
        json={"due_on": str(today - timedelta(days=60)), "version": loan["version"]},
    )
    assert r.status_code == 422

    def titles(path: str, **params: Any) -> list[str]:
        r = admin.get(_url(library, path), params=params)
        assert r.status_code == 200, r.text
        return [x["work"]["title"] for x in r.json()]

    assert titles("loans/overview") == ["Malý princ"]
    assert titles("loans/overview", state="overdue") == ["Malý princ"]
    assert titles("loans/overview", direction="in") == []
    assert titles("reminders") == ["Malý princ"]
    detail = admin.get(_url(library, f"works/{data['prince']['id']}/detail")).json()
    assert [x["id"] for x in detail["loans"]] == [loan["id"]]

    # returning it ends the reminder; undo brings it back
    r = admin.patch(
        _url(library, f"loans/{loan['id']}"),
        json={"returned_on": str(today), "version": loan["version"]},
    )
    assert r.status_code == 200, r.text
    group = admin.get(_url(library, "history"), params={"entity_id": loan["id"]}).json()[0]
    assert titles("reminders") == []
    assert titles("loans/overview", state="returned") == ["Malý princ"]
    r = admin.post(_url(library, f"history/{group['group_id']}/revert"))
    assert r.status_code == 200, r.text
    assert titles("reminders") == ["Malý princ"]

    # borrowed in: a copy we do not own, due later than the reminder window
    borrowed = _item(admin, library, data["tale"]["id"])
    _post(
        admin,
        library,
        "loans",
        {
            "item_id": borrowed["id"],
            "direction": "in",
            "person_id": p["fero"]["id"],
            "lent_on": str(today),
            "due_on": str(today + timedelta(days=30)),
        },
    )
    assert titles("loans/overview", direction="in") == ["Žltá rozprávka"]
    assert titles("reminders") == ["Malý princ"]


def test_calendar_export_and_feed(
    admin: Client, library: str, client_factory: Callable[[], Client], app: Any
) -> None:
    data = _setup(admin, library)
    p = _people(admin, library)
    yesterday = date.today() - timedelta(days=1)
    _post(
        admin,
        library,
        "readings",
        {
            "work_id": data["tale"]["id"],
            "participants": [{"person_id": p["eva"]["id"]}],
            "status": "finished",
            "finished_on": str(yesterday),
            "rating": 4,
        },
    )
    item = _item(admin, library, data["prince"]["id"])
    _post(
        admin,
        library,
        "loans",
        {
            "item_id": item["id"],
            "direction": "out",
            "person_id": p["fero"]["id"],
            "lent_on": str(yesterday),
            "due_on": str(date.today() + timedelta(days=14)),
            "note": "Obal; pozor, roztrhnutý",
        },
    )

    r = admin.get(_url(library, "calendar.ics"))
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/calendar")
    body = r.text
    assert body.startswith("BEGIN:VCALENDAR\r\n")
    assert body.endswith("END:VCALENDAR\r\n")
    assert f"DTSTART;VALUE=DATE:{yesterday:%Y%m%d}" in body
    assert "Žltá rozprávka – Ľubica Bystrá" in body
    assert "Malý princ – Fero Sused" in body
    assert "Obal\\; pozor\\, roztrhnutý" in body
    assert all(len(line.encode()) <= 75 for line in body.split("\r\n"))

    # a secret feed link works without a session and can be revoked
    assert admin.get(_url(library, "calendar-feed")).json()["active"] is False
    url = admin.post(_url(library, "calendar-feed")).json()["url"]
    path = url[url.index("/ics/") :]
    anonymous = client_factory()
    assert anonymous.get(path).status_code == 200
    assert "Žltá rozprávka" in anonymous.get(path).text
    assert anonymous.get("/ics/wrong-token.ics").status_code == 404
    # a new link replaces the old one
    url2 = admin.post(_url(library, "calendar-feed")).json()["url"]
    assert anonymous.get(path).status_code == 404
    path2 = url2[url2.index("/ics/") :]
    assert anonymous.get(path2).status_code == 200
    assert admin.delete(_url(library, "calendar-feed")).status_code == 204
    assert anonymous.get(path2).status_code == 404


def test_m4_idor_and_roles(
    admin: Client, library: str, outsider: Client, client_factory: Callable[[], Client]
) -> None:
    data = _setup(admin, library)
    p = _people(admin, library)
    reading = _post(
        admin,
        library,
        "readings",
        {"work_id": data["tale"]["id"], "participants": [{"person_id": p["eva"]["id"]}]},
    )
    item = _item(admin, library, data["prince"]["id"])
    loan = _post(
        admin,
        library,
        "loans",
        {
            "item_id": item["id"],
            "direction": "out",
            "person_id": p["fero"]["id"],
            "lent_on": str(date.today()),
        },
    )
    url = admin.post(_url(library, "calendar-feed")).json()["url"]
    path = url[url.index("/ics/") :]

    for path_ in (
        f"readings/{reading['id']}",
        f"loans/{loan['id']}",
        "readings/overview",
        "loans/overview",
        "reminders",
        "calendar.ics",
        "calendar-feed",
    ):
        assert outsider.get(_url(library, path_)).status_code == 404, path_
    assert outsider.post(_url(library, "calendar-feed")).status_code == 404

    # records of another library cannot be referenced from one's own
    own = outsider.get("/api/v1/libraries").json()[0]["id"]
    me = outsider.get(_url(own, "people/me")).json()
    r = outsider.post(
        _url(own, "readings"),
        json={"work_id": data["tale"]["id"], "participants": [{"person_id": me["id"]}]},
    )
    assert r.status_code == 422
    r = outsider.post(
        _url(own, "loans"),
        json={
            "item_id": item["id"],
            "direction": "in",
            "person_id": me["id"],
            "lent_on": str(date.today()),
        },
    )
    assert r.status_code == 422
    assert outsider.get(_url(own, "readings/overview")).json() == []

    # viewers read but do not write; a removed member's feed stops working
    viewer = invite_and_register(admin, client_factory(), library, "viewer", "vera@example.org")
    assert viewer.get(_url(library, "readings/overview")).status_code == 200
    r = viewer.post(
        _url(library, "readings"),
        json={"work_id": data["tale"]["id"], "participants": [{"person_id": p["eva"]["id"]}]},
    )
    assert r.status_code == 403
    feed = viewer.post(_url(library, "calendar-feed")).json()["url"]
    feed_path = feed[feed.index("/ics/") :]
    anonymous = client_factory()
    assert anonymous.get(feed_path).status_code == 200
    members = admin.get(f"/api/v1/libraries/{library}/members").json()
    vera = next(m for m in members if m["email"] == "vera@example.org")
    assert admin.delete(f"/api/v1/libraries/{library}/members/{vera['user_id']}").status_code == 204
    assert anonymous.get(feed_path).status_code == 404
    assert anonymous.get(path).status_code == 200
