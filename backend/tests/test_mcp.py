"""Milestone M5: OAuth for MCP clients, MCP tools, proposals and their approval."""

import base64
import hashlib
import json
import secrets
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from polica.app import create_app
from polica.config import Settings
from tests.conftest import Client, invite_and_register
from tests.test_browse import _post, _setup, _url

REDIRECT = "https://claude.ai/api/mcp/auth_callback"
RESOURCE = "http://localhost/mcp"


def register(http: TestClient) -> dict[str, Any]:
    r = http.post(
        "/register",
        json={
            "redirect_uris": [REDIRECT],
            "client_name": "Claude",
            "token_endpoint_auth_method": "client_secret_post",
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "scope": "claudeai",
        },
    )
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def authorize(
    http: TestClient, user: Client, library: str, client: dict[str, Any], **answer: Any
) -> dict[str, Any]:
    verifier = secrets.token_urlsafe(48)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    )
    r = http.get(
        "/authorize",
        params={
            "response_type": "code",
            "client_id": client["client_id"],
            "redirect_uri": REDIRECT,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "state": "abc",
            "resource": RESOURCE,
        },
        follow_redirects=False,
    )
    assert r.status_code == 302, r.text
    consent = urlsplit(r.headers["location"])
    assert consent.path == "/oauth/consent"
    key = parse_qs(consent.query)["request"][0]

    info = user.get(f"/api/v1/oauth/requests/{key}")
    assert info.status_code == 200, info.text
    assert info.json()["client_name"] == "Claude"
    assert info.json()["redirect_host"] == "claude.ai"
    r = user.post(
        f"/api/v1/oauth/requests/{key}",
        json={"approve": True, "library_id": library, **answer},
    )
    assert r.status_code == 200, r.text
    back = urlsplit(r.json()["redirect_url"])
    assert f"{back.scheme}://{back.netloc}{back.path}" == REDIRECT
    query = parse_qs(back.query)
    assert query["state"] == ["abc"]

    r = http.post(
        "/token",
        data={
            "grant_type": "authorization_code",
            "code": query["code"][0],
            "redirect_uri": REDIRECT,
            "client_id": client["client_id"],
            "client_secret": client["client_secret"],
            "code_verifier": verifier,
            "resource": RESOURCE,
        },
    )
    assert r.status_code == 200, r.text
    return r.json()  # type: ignore[no-any-return]


class Mcp:
    def __init__(self, http: TestClient, token: str) -> None:
        self.http = http
        self.token = token
        self.n = 0

    def rpc(self, method: str, params: dict[str, Any] | None = None) -> Any:
        self.n += 1
        r = self.http.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": self.n, "method": method, "params": params or {}},
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/json, text/event-stream",
                "MCP-Protocol-Version": "2025-11-25",
            },
        )
        assert r.status_code == 200, r.text
        return r.json()

    def call(self, tool: str, **args: Any) -> Any:
        """Structured result of a tool; raises on a tool error."""
        body = self.rpc("tools/call", {"name": tool, "arguments": args})
        assert "result" in body, body
        result = body["result"]
        if result.get("isError"):
            raise ToolFailed(result["content"][0]["text"])
        return result["structuredContent"]


class ToolFailed(Exception):
    pass


def connect(http: TestClient, user: Client, library: str, **answer: Any) -> Mcp:
    tokens = authorize(http, user, library, register(http), **answer)
    return Mcp(http, tokens["access_token"])


def test_discovery_and_unauthorized(http: TestClient) -> None:
    r = http.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert r.status_code == 401
    assert "resource_metadata=" in r.headers["www-authenticate"]
    prm = http.get("/.well-known/oauth-protected-resource/mcp").json()
    assert prm["resource"] == RESOURCE
    meta = http.get("/.well-known/oauth-authorization-server").json()
    assert meta["issuer"] == "http://localhost"
    assert meta["registration_endpoint"] == "http://localhost/register"
    assert meta["code_challenge_methods_supported"] == ["S256"]


def test_oauth_flow_tools_and_refresh(http: TestClient, admin: Client, library: str) -> None:
    assert admin.get("/api/v1/mcp/info").json() == {"enabled": True, "url": RESOURCE}
    data = _setup(admin, library)
    client = register(http)
    tokens = authorize(http, admin, library, client)
    assert set(tokens["scope"].split()) == {"library:read", "library:propose"}
    mcp = Mcp(http, tokens["access_token"])

    tools = {t["name"] for t in mcp.rpc("tools/list")["result"]["tools"]}
    assert {"search_library", "get_work", "propose_changes", "withdraw_changes"} <= tools

    found = mcp.call("search_library", query="maly princ")
    assert [w["title"] for w in found["works"]] == ["Malý princ"]
    detail = mcp.call("get_work", work_id=data["prince"]["id"])
    assert detail["work"]["title"] == "Malý princ"
    assert detail["shelves"][0]["shelf"] == "Tretia"
    shelf = mcp.call("get_shelf", shelf_id=data["shelf"]["id"])
    assert [i["title"] for i in shelf["items"]] == ["Malý princ"]
    tree = mcp.call("list_locations")
    assert tree["rooms"][0]["name"] == "Obývačka"

    # refresh rotates the tokens; the old refresh token stops working
    form = {
        "grant_type": "refresh_token",
        "refresh_token": tokens["refresh_token"],
        "client_id": client["client_id"],
        "client_secret": client["client_secret"],
    }
    r = http.post("/token", data=form)
    assert r.status_code == 200, r.text
    assert http.post("/token", data=form).status_code == 400
    mcp.token = r.json()["access_token"]
    assert mcp.call("list_people")["people"] is not None

    # the user sees and revokes the connection; the token stops working at once
    conns = admin.get("/api/v1/mcp/connections").json()
    assert len(conns) == 1
    assert conns[0]["client_name"] == "Claude"
    assert admin.delete(f"/api/v1/mcp/connections/{conns[0]['id']}").status_code == 204
    r = http.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 9, "method": "tools/list"},
        headers={"Authorization": f"Bearer {mcp.token}", "Accept": "application/json"},
    )
    assert r.status_code == 401


def _new_book(shelf_id: str) -> list[dict[str, Any]]:
    return [
        {"op": "create", "entity": "creator", "ref": "author", "data": {"name": "Oto Vzorový"}},
        {
            "op": "create",
            "entity": "work",
            "ref": "work",
            "data": {
                "title": "Tichý potok",
                "contributors": [{"creator_id": "$ref:author"}],
                "first_published_year": 2001,
            },
            "reason": "spine on the shelf photo",
            "confidence": 0.9,
            "evidence": "photo of shelf Tretia",
        },
        {
            "op": "create",
            "entity": "edition",
            "ref": "edition",
            "data": {"format": "print_book", "work_ids": ["$ref:work"]},
        },
        {
            "op": "create",
            "entity": "item",
            "data": {"edition_id": "$ref:edition", "shelf_id": shelf_id, "shelf_position": 2},
        },
    ]


def test_proposals_change_nothing_until_approved(
    http: TestClient, admin: Client, library: str
) -> None:
    data = _setup(admin, library)
    mcp = connect(http, admin, library)
    prince = data["prince"]

    out = mcp.call(
        "propose_changes",
        title="Nové knihy z police",
        changes=[
            *_new_book(data["shelf"]["id"]),
            {
                "op": "update",
                "entity": "work",
                "id": prince["id"],
                "version": prince["version"],
                "data": {"subjects": ["Rozprávky"]},
            },
            {"op": "create", "entity": "creator", "data": {"name": "antoine de saint-exupery"}},
        ],
        idempotency_key="call-1",
    )
    assert out["status"] == "waiting_for_approval"
    assert out["url"].endswith(f"/proposals/{out['change_set_id']}")
    assert out["changes"][5]["warnings"][0]["code"] == "possible_duplicate"
    set_id = out["change_set_id"]

    # nothing changed in the library
    assert mcp.call("search_library", query="tichy potok")["total"] == 0
    assert admin.get(_url(library, f"works/{prince['id']}")).json()["subjects"] == []

    # retrying with the same key does not store anything twice
    again = mcp.call(
        "propose_changes",
        title="x",
        changes=_new_book(data["shelf"]["id"]),
        idempotency_key="call-1",
    )
    assert again["repeated_call"] is True
    assert again["change_set_id"] == set_id

    # the review screen shows the set
    assert admin.get(_url(library, "proposals/count")).json() == {"pending": 6}
    detail = admin.get(_url(library, f"change-sets/{set_id}")).json()
    assert detail["status"] == "pending"
    assert detail["client_name"] == "Claude"
    changes = detail["changes"]
    assert [c["op"] for c in changes] == ["create"] * 4 + ["update", "create"]
    assert changes[1]["label"] == "Tichý potok"
    assert changes[1]["confidence"] == 0.9
    assert changes[4]["before"] == {"subjects": []}
    assert changes[4]["current"]["subjects"] == []
    assert changes[3]["depends_on"] == ["edition"]
    assert detail["labels"][data["shelf"]["id"]] == "Obývačka › Biely regál › Tretia"
    assert detail["labels"][prince["id"]] == "Malý princ"

    # an item cannot be approved without the edition it refers to
    r = admin.post(_url(library, "proposals/approve"), json={"change_ids": [changes[3]["id"]]})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "dependency"

    # the book is edited meanwhile: its proposal becomes a conflict
    admin.patch(
        _url(library, f"works/{prince['id']}"),
        json={"description": "Klasika", "version": prince["version"]},
    )
    ids = [c["id"] for c in changes[:5]]
    r = admin.post(_url(library, "proposals/approve"), json={"change_ids": ids})
    assert r.status_code == 200, r.text
    result = r.json()
    assert len(result["applied"]) == 4
    assert result["conflicts"] == [changes[4]["id"]]

    found = mcp.call("search_library", query="tichy potok")
    assert found["total"] == 1
    work = mcp.call("get_work", work_id=found["works"][0]["id"])
    assert work["creators"][0]["name"] == "Oto Vzorový"
    assert work["items"][0]["shelf_id"] == data["shelf"]["id"]
    history = admin.get(_url(library, "history"), params={"limit": 10}).json()
    assert history[0]["source"] == "mcp"

    # approve the conflict anyway, reject the duplicate author with a comment
    r = admin.post(
        _url(library, "proposals/approve"), json={"change_ids": [changes[4]["id"]], "force": True}
    )
    assert r.status_code == 200
    assert r.json()["applied"] == [changes[4]["id"]]
    assert admin.get(_url(library, f"works/{prince['id']}")).json()["subjects"] == ["Rozprávky"]
    r = admin.post(
        _url(library, "proposals/reject"),
        json={"change_ids": [changes[5]["id"]], "comment": "Tento autor už existuje."},
    )
    assert r.status_code == 200, r.text
    detail = mcp.call("get_change_set", change_set_id=set_id)
    assert detail["status"] == "done"
    assert detail["changes"][5]["comment"] == "Tento autor už existuje."
    assert detail["counts"] == {"approved": 5, "rejected": 1}

    # the whole approval can be undone from history
    group = result["history_group_id"]
    assert admin.post(_url(library, f"history/{group}/revert")).status_code == 200
    assert mcp.call("search_library", query="tichy potok")["total"] == 0


def test_invalid_proposals_are_refused(http: TestClient, admin: Client, library: str) -> None:
    data = _setup(admin, library)
    mcp = connect(http, admin, library)

    def refused(changes: list[dict[str, Any]], **kw: Any) -> dict[str, Any]:
        with pytest.raises(ToolFailed) as exc:
            mcp.call("propose_changes", title="Chyba", changes=changes, **kw)
        text = str(exc.value)
        return json.loads(text[text.index("{") :])  # type: ignore[no-any-return]

    # unknown reference, invalid data, records that cannot be proposed
    err = refused([{"op": "create", "entity": "item", "data": {"edition_id": "$ref:nope"}}])
    assert err["error"] == "unknown_ref"
    err = refused([{"op": "create", "entity": "work", "data": {"title": ""}}])
    assert err["error"] == "invalid_input"
    assert err["index"] == 0
    assert refused([{"op": "create", "entity": "view", "data": {"name": "x"}}])["entity"] == "view"
    # validated as if applied: a second open loan of the same copy is refused
    item = admin.get(_url(library, f"works/{data['prince']['id']}/detail")).json()["items"][0]
    fero = _post(admin, library, "people", {"kind": "contact", "name": "Fero"})
    loan = {
        "item_id": item["id"],
        "person_id": fero["id"],
        "direction": "out",
        "lent_on": "2026-12-01",
    }
    err = refused(
        [
            {"op": "create", "entity": "loan", "data": loan},
            {"op": "create", "entity": "loan", "data": loan},
        ]
    )
    assert err["error"] == "on_loan"
    assert err["index"] == 1
    # a stale version is reported so the client reads the record again
    err = refused(
        [
            {
                "op": "update",
                "entity": "work",
                "id": data["prince"]["id"],
                "version": 99,
                "data": {"title": "X"},
            }
        ]
    )
    assert err["error"] == "stale"
    # move only changes the place of a copy
    err = refused([{"op": "move", "entity": "item", "id": item["id"], "data": {"note": "x"}}])
    assert err["error"] == "invalid_move"
    assert admin.get(_url(library, "proposals/count")).json() == {"pending": 0}


def test_withdraw_and_add_to_set(http: TestClient, admin: Client, library: str) -> None:
    data = _setup(admin, library)
    mcp = connect(http, admin, library)
    first = mcp.call("propose_changes", title="Sada", changes=_new_book(data["shelf"]["id"]))
    # later changes in the same set may refer to records proposed earlier
    second = mcp.call(
        "propose_changes",
        change_set_id=first["change_set_id"],
        changes=[
            {
                "op": "create",
                "entity": "wish",
                "data": {
                    "person_id": _post(
                        admin, library, "people", {"kind": "household", "name": "Eva"}
                    )["id"],
                    "work_id": "$ref:work",
                    "kind": "read",
                },
            }
        ],
    )
    assert second["change_set_id"] == first["change_set_id"]
    wish_id = second["changes"][0]["change_id"]
    assert mcp.call("withdraw_changes", change_ids=[wish_id])["withdrawn"] == [wish_id]
    sets = mcp.call("list_change_sets")["change_sets"]
    assert sets[0]["counts"] == {"pending": 4, "withdrawn": 1}
    ids = [c["change_id"] for c in first["changes"]]
    r = admin.post(_url(library, "proposals/approve"), json={"change_ids": ids})
    assert r.status_code == 200, r.text
    # decided proposals cannot be withdrawn any more
    with pytest.raises(ToolFailed):
        mcp.call("withdraw_changes", change_ids=[ids[0]])


def test_approve_with_changes(http: TestClient, admin: Client, library: str) -> None:
    _setup(admin, library)
    mcp = connect(http, admin, library)
    out = mcp.call(
        "propose_changes",
        title="Autor",
        changes=[{"op": "create", "entity": "creator", "data": {"name": "Jan Prklad"}}],
    )
    cid = out["changes"][0]["change_id"]
    r = admin.post(
        _url(library, "proposals/approve"),
        json={"change_ids": [cid], "overrides": {cid: {"name": "Ján Príklad"}}},
    )
    assert r.status_code == 200, r.text
    detail = admin.get(_url(library, f"change-sets/{out['change_set_id']}")).json()
    change = detail["changes"][0]
    assert change["status"] == "modified"
    assert change["applied_data"] == {"name": "Ján Príklad"}
    assert change["current"]["name"] == "Ján Príklad"


def test_change_set_filters(http: TestClient, admin: Client, library: str) -> None:
    _setup(admin, library)
    mcp = connect(http, admin, library)
    sure = mcp.call(
        "propose_changes",
        title="Isty autor",
        changes=[
            {"op": "create", "entity": "creator", "data": {"name": "Eva Istá"}, "confidence": 0.95}
        ],
    )["change_set_id"]
    unsure = mcp.call(
        "propose_changes",
        title="Neisté zoznamy",
        changes=[
            {"op": "create", "entity": "series", "data": {"name": "Rad A"}, "confidence": 0.95},
            {"op": "create", "entity": "series", "data": {"name": "Rad B"}, "confidence": 0.6},
        ],
    )["change_set_id"]

    def ids(**query: str) -> list[str]:
        r = admin.get(_url(library, "change-sets"), params=query)
        assert r.status_code == 200, r.text
        return [s["id"] for s in r.json()]

    assert ids() == [unsure, sure]
    assert ids(entity_type="creator") == [sure]
    assert ids(entity_type="series", status="open") == [unsure]
    assert ids(confidence="high") == [sure]
    assert ids(confidence="low") == [unsure]
    assert ids(client="Claude") == [unsure, sure]
    assert ids(client="Iný klient") == []
    listed = admin.get(_url(library, "change-sets")).json()[0]
    assert listed["entity_types"] == ["series"]
    assert listed["min_confidence"] == 0.6
    facets = admin.get(_url(library, "change-sets/facets")).json()
    assert facets == {"entity_types": ["creator", "series"], "clients": ["Claude"]}


def test_roles_scopes_and_idor(
    http: TestClient,
    admin: Client,
    library: str,
    outsider: Client,
    client_factory: Any,
) -> None:
    data = _setup(admin, library)
    viewer = invite_and_register(admin, client_factory(), library, "viewer", "v@example.org")
    editor = invite_and_register(admin, client_factory(), library, "editor", "e@example.org")

    # a viewer's connection can only read
    ro = connect(http, viewer, library)
    assert ro.call("search_library")["total"] == 3
    with pytest.raises(ToolFailed, match="only read"):
        ro.call("propose_changes", title="x", changes=_new_book(data["shelf"]["id"]))

    # an editor may propose but not approve
    ed = connect(http, editor, library)
    out = ed.call("propose_changes", title="Od editora", changes=_new_book(data["shelf"]["id"]))
    ids = [c["change_id"] for c in out["changes"]]
    r = editor.post(_url(library, "proposals/approve"), json={"change_ids": ids})
    assert r.status_code == 403
    r = viewer.post(_url(library, "proposals/reject"), json={"change_ids": ids})
    assert r.status_code == 403
    # only the author withdraws
    with pytest.raises(ToolFailed):
        connect(http, admin, library).call("withdraw_changes", change_ids=ids[:1])

    # an outsider cannot connect to the library nor see its proposals
    r = outsider.get(_url(library, f"change-sets/{out['change_set_id']}"))
    assert r.status_code == 404
    assert outsider.get(_url(library, "change-sets")).status_code == 404
    assert outsider.get(_url(library, "change-sets/facets")).status_code == 404
    r = outsider.post(_url(library, "proposals/approve"), json={"change_ids": ids})
    assert r.status_code == 404
    client = register(http)
    with pytest.raises(AssertionError):
        authorize(http, outsider, library, client)

    # a connection to another library cannot reach this library's records
    own = outsider.get("/api/v1/libraries").json()[0]["id"]
    other = connect(http, outsider, own)
    with pytest.raises(ToolFailed, match="not_found"):
        other.call("get_work", work_id=data["prince"]["id"])
    with pytest.raises(ToolFailed, match="not_found"):
        other.call("get_change_set", change_set_id=out["change_set_id"])
    with pytest.raises(ToolFailed):
        other.call(
            "propose_changes",
            title="x",
            changes=[
                {
                    "op": "update",
                    "entity": "work",
                    "id": data["prince"]["id"],
                    "data": {"title": "Ukradnuté"},
                }
            ],
        )
    with pytest.raises(ToolFailed):
        other.call("withdraw_changes", change_ids=ids[:1])

    # a member who leaves the library loses MCP access at once
    r = admin.delete(f"/api/v1/libraries/{library}/members/{editor.user['id']}")
    assert r.status_code == 204, r.text
    r = http.post(
        "/mcp",
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        headers={"Authorization": f"Bearer {ed.token}", "Accept": "application/json"},
    )
    assert r.status_code == 401


def test_consent_denied_and_bad_requests(http: TestClient, admin: Client, library: str) -> None:
    client = register(http)
    r = http.get(
        "/authorize",
        params={
            "response_type": "code",
            "client_id": client["client_id"],
            "redirect_uri": REDIRECT,
            "code_challenge": "x" * 43,
            "code_challenge_method": "S256",
            "resource": "https://elsewhere.example/mcp",
        },
        follow_redirects=False,
    )
    assert "invalid_target" in r.headers.get("location", r.text)
    r = http.get(
        "/authorize",
        params={
            "response_type": "code",
            "client_id": client["client_id"],
            "redirect_uri": "https://evil.example/cb",
            "code_challenge": "x" * 43,
            "code_challenge_method": "S256",
        },
        follow_redirects=False,
    )
    assert r.status_code == 400
    r = http.get(
        "/authorize",
        params={
            "response_type": "code",
            "client_id": client["client_id"],
            "redirect_uri": REDIRECT,
            "code_challenge": "x" * 43,
            "code_challenge_method": "S256",
            "state": "s1",
        },
        follow_redirects=False,
    )
    key = parse_qs(urlsplit(r.headers["location"]).query)["request"][0]
    # consent needs a signed-in user
    anon = TestClient(http.app, base_url="http://localhost")
    assert anon.get(f"/api/v1/oauth/requests/{key}").status_code == 401
    r = admin.post(f"/api/v1/oauth/requests/{key}", json={"approve": False})
    query = parse_qs(urlsplit(r.json()["redirect_url"]).query)
    assert query == {"error": ["access_denied"], "state": ["s1"]}
    # a request is answered once
    assert admin.post(f"/api/v1/oauth/requests/{key}", json={"approve": False}).status_code == 404


def test_mcp_needs_https_public_url(settings: Settings) -> None:
    plain = settings.model_copy(update={"public_url": "http://library.example.org"})
    app = create_app(plain)
    with TestClient(app, base_url="http://library.example.org") as c:
        assert c.post("/mcp", json={}).status_code in (404, 405)
        assert c.get("/.well-known/oauth-authorization-server").status_code == 404
    assert app.state.polica.mcp_active is False
