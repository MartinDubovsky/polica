"""Regression tests of the security audit before the first public release."""

import io
import json
import sqlite3
import time
import zipfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient

from polica import cli
from polica.config import Settings
from polica.db import utcnow
from polica.files import probe
from polica.models import McpToken, OAuthClient
from polica.security import ratelimit
from polica.services import oauth, transfer
from tests.conftest import PASSWORD, SETUP_CODE, Client, invite_and_register
from tests.test_browse import _post, _setup, _url
from tests.test_mcp import REDIRECT, RESOURCE, Mcp, ToolFailed, authorize, connect, register


def _account(email: str = "a@example.org", **extra: Any) -> dict[str, Any]:
    return {"email": email, "display_name": "A", "password": PASSWORD, **extra}


# ---------------------------------------------------------------- first run


def test_first_account_needs_the_code_from_the_log(app: Any) -> None:
    http = TestClient(app, base_url="http://localhost")
    assert http.post("/api/v1/setup", json=_account()).status_code == 422
    r = http.post("/api/v1/setup", json=_account(setup_code="WRONG"))
    assert (r.status_code, r.json()["error"]["code"]) == (403, "setup_code_invalid")
    # case, spaces and dashes do not matter
    r = http.post("/api/v1/setup", json=_account(setup_code=" test code"))
    assert r.status_code == 201


def test_guessing_the_setup_code_is_limited(app: Any, settings: Settings) -> None:
    http = TestClient(app, base_url="http://localhost")
    codes = [
        http.post("/api/v1/setup", json=_account(setup_code=f"GUESS-{i}")).status_code
        for i in range(settings.login_max_failures * 4 + 1)
    ]
    assert codes[-1] == 429
    assert set(codes[:-1]) == {403}


def test_only_one_of_simultaneous_setups_wins(app: Any, settings: Settings) -> None:
    def attempt(i: int) -> int:
        http = TestClient(app, base_url="http://localhost")
        body = _account(f"user{i}@example.org", setup_code=SETUP_CODE)
        return http.post("/api/v1/setup", json=body).status_code

    with ThreadPoolExecutor(6) as pool:
        assert sorted(pool.map(attempt, range(6))) == [201, 409, 409, 409, 409, 409]
    with sqlite3.connect(settings.database_path) as c:
        assert c.execute("SELECT count(*) FROM users").fetchone()[0] == 1


def test_reset_password_command(
    admin: Client,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(cli, "get_settings", lambda: settings)
    assert cli.run(["reset-password", "nobody@example.org"]) == 1
    capsys.readouterr()
    assert cli.run(["reset-password", "Admin@example.org"]) == 0
    password = capsys.readouterr().out.splitlines()[0].rsplit(" ", 1)[1]
    assert admin.get("/api/v1/auth/session").json() is None  # signed out everywhere
    assert admin.login("admin@example.org").status_code == 401
    assert admin.login("admin@example.org", password).status_code == 200


# ---------------------------------------------------------------- request bodies


def test_bodies_are_limited_before_they_are_read(app: Any, admin: Client, library: str) -> None:
    anonymous = TestClient(app, base_url="http://localhost")
    big = json.dumps({"email": "x" * 100_000, "password": "y"})
    headers = {"content-type": "application/json"}
    r = anonymous.post("/api/v1/auth/login", content=big, headers=headers)
    assert (r.status_code, r.json()["error"]["code"]) == (413, "body_too_large")

    def stream() -> Any:  # no Content-Length: counted while it arrives
        for _ in range(100):
            yield b" " * 1024

    r = anonymous.post("/api/v1/auth/login", content=stream(), headers=headers)
    assert r.status_code == 413

    # an upload is refused before its body is parsed
    multipart = {"content-type": "multipart/form-data; boundary=x"}
    for path in ("libraries/import", f"libraries/{library}/media"):
        for cookies in ({}, {"cookie": "polica_session=made-up"}):
            r = anonymous.post(f"/api/v1/{path}", content=b"junk", headers=multipart | cookies)
            assert r.status_code == 401, path

    r = admin.http.post(
        _url(library, "works"),
        content=b"[" + b" " * 5_000_000 + b"]",
        headers=headers | {"X-CSRF-Token": admin.csrf},
    )
    assert r.status_code == 413


# ---------------------------------------------------------------- login limits


def _failures(http: TestClient, header: str, values: list[str]) -> list[int]:
    return [
        http.post(
            "/api/v1/auth/login",
            json={"email": f"nobody{i}@example.org", "password": "wrong wrong"},
            headers={header: value},
        ).status_code
        for i, value in enumerate(values)
    ]


def test_a_made_up_address_does_not_avoid_the_limit(app: Any, settings: Settings) -> None:
    http = TestClient(app, base_url="http://localhost")
    n = settings.login_max_failures * 4
    codes = _failures(http, "CF-Connecting-IP", [f"192.0.2.{i}" for i in range(n + 1)])
    assert codes[-1] == 429


def test_the_address_from_a_trusted_proxy(app: Any, settings: Settings) -> None:
    settings.client_ip_header = "X-Forwarded-For"
    http = TestClient(app, base_url="http://localhost")
    n = settings.login_max_failures * 4
    # only the last address is the proxy's own word
    codes = _failures(http, "X-Forwarded-For", [f"192.0.2.{i}, 198.51.100.1" for i in range(n + 1)])
    assert codes[-1] == 429
    assert _failures(http, "X-Forwarded-For", ["198.51.100.2"]) == [401]


def test_limiter_forgets_old_and_excess_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ratelimit, "MAX_KEYS", 10)
    limiter = ratelimit.SlidingWindowLimiter(2, 60)
    for i in range(50):
        assert not limiter.is_blocked(f"key{i}")  # asking stores nothing
    assert not limiter._events
    for i in range(50):
        limiter.hit(f"key{i}")
    assert len(limiter._events) == 10
    limiter.hit("key49")
    assert limiter.is_blocked("key49")


def test_login_fields_are_short(app: Any) -> None:
    http = TestClient(app, base_url="http://localhost")
    for body in (
        {"email": "a" * 400, "password": "x"},
        {"email": "a@example.org", "password": "x" * 2000},
    ):
        assert http.post("/api/v1/auth/login", json=body).status_code == 422


# ---------------------------------------------------------------- proposals


def test_personal_notes_do_not_leak_through_proposals(
    app: Any, admin: Client, library: str, client_factory: Callable[[], Client]
) -> None:
    work_id = _setup(admin, library)["prince"]["id"]
    viewer = invite_and_register(admin, client_factory(), library, "viewer", "v@example.org")
    with TestClient(app, base_url="http://localhost") as http:
        mcp = connect(http, admin, library)
        mine = _post(
            admin,
            library,
            "notes",
            {"work_id": work_id, "kind": "note", "text": "SECRET", "personal": True},
        )
        for change in (
            {"op": "delete", "entity": "note", "id": mine["id"]},
            {"op": "update", "entity": "note", "id": mine["id"], "data": {"text": "x"}},
        ):
            with pytest.raises(ToolFailed, match="personal"):
                mcp.call("propose_changes", title="Poznámky", changes=[change])

        # a shared note proposed for a change and made personal afterwards
        shared = _post(
            admin,
            library,
            "notes",
            {"work_id": work_id, "kind": "note", "text": "Spoločná", "personal": False},
        )
        made = mcp.call(
            "propose_changes",
            title="Poznámky",
            changes=[
                {"op": "update", "entity": "note", "id": shared["id"], "data": {"text": "nové"}}
            ],
        )
        set_id = made["change_set_id"]
        r = admin.patch(
            _url(library, f"notes/{shared['id']}"),
            json={"version": shared["version"], "personal": True, "text": "SECRET"},
        )
        assert r.status_code == 200, r.text
        r = viewer.get(_url(library, f"change-sets/{set_id}"))
        assert r.status_code == 200, r.text
        assert "SECRET" not in r.text
        assert r.json()["changes"][0]["current"] is None
        assert "SECRET" in admin.get(_url(library, f"change-sets/{set_id}")).text


# ---------------------------------------------------------------- files


def _zip(entries: dict[str, bytes]) -> io.BytesIO:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in entries.items():
            z.writestr(name, data)
    out.seek(0)
    return out


def test_import_counts_all_records_together(admin: Client, monkeypatch: pytest.MonkeyPatch) -> None:
    manifest = json.dumps({"format": transfer.FORMAT, "version": transfer.VERSION}).encode()

    def send(archive: io.BytesIO) -> Any:
        return admin.http.post(
            "/api/v1/libraries/import",
            files={"file": ("x.zip", archive, "application/zip")},
            headers={"X-CSRF-Token": admin.csrf},
        )

    monkeypatch.setattr(transfer, "MAX_JSON_OBJECTS", 1000)
    r = send(_zip({"manifest.json": manifest, "data/work.json": b"[" + b"{}," * 2000 + b"{}]"}))
    assert r.json()["error"]["code"] in ("import_too_large", "import_invalid"), r.text

    assert transfer._one_import.acquire(blocking=False)
    try:
        r = send(_zip({"manifest.json": manifest}))
        assert (r.status_code, r.json()["error"]["code"]) == (409, "import_busy")
    finally:
        transfer._one_import.release()


def test_names_with_a_lot_of_space_are_quick() -> None:
    start = time.perf_counter()
    assert probe.names("Jana" + " " * 200_000 + "Nová") == ["Jana"]
    assert probe.names("Verne,   Jules  &  Nová, Jana") == ["Jules Verne", "Jana Nová"]
    assert time.perf_counter() - start < 0.5


# ---------------------------------------------------------------- invitations


def _invite(c: Client, library: str, role: str = "editor") -> str:
    r = c.post(f"/api/v1/libraries/{library}/invites", json={"role": role})
    assert r.status_code == 201, r.text
    return str(r.json()["token"])


def test_an_invitation_works_once(
    admin: Client, library: str, client_factory: Callable[[], Client]
) -> None:
    token = _invite(admin, library)

    def join(i: int) -> int:
        return (
            client_factory()
            .post("/api/v1/auth/register", json=_account(f"u{i}@example.org", token=token))
            .status_code
        )

    with ThreadPoolExecutor(5) as pool:
        codes = sorted(pool.map(join, range(5)))
    assert codes.count(201) == 1, codes
    members = admin.get(f"/api/v1/libraries/{library}/members").json()
    assert len(members) == 2


def test_a_removed_member_cannot_use_their_own_invitation(
    admin: Client, library: str, client_factory: Callable[[], Client]
) -> None:
    manager = invite_and_register(admin, client_factory(), library, "manager", "m@example.org")
    token = _invite(manager, library)
    r = admin.delete(f"/api/v1/libraries/{library}/members/{manager.user['id']}")
    assert r.status_code == 204, r.text
    r = manager.post("/api/v1/invites/accept", json={"token": token})
    assert r.status_code == 404, r.text


# ---------------------------------------------------------------- OAuth


@pytest.mark.parametrize(
    "uri",
    [
        "http://evil.example/cb",
        "https://claude.ai@evil.example/cb",
        "https://claude.ai/cb#x",
        "javascript:alert(1)//",
        "data:text/html,x",
    ],
)
def test_redirect_addresses(app: Any, uri: str) -> None:
    with TestClient(app, base_url="http://localhost") as http:
        r = http.post("/register", json={"redirect_uris": [uri], "client_name": "X"})
        assert r.status_code == 400, r.text
        r = http.post(
            "/register",
            json={"redirect_uris": ["http://localhost:3118/callback"], "client_name": "X"},
        )
        assert r.status_code == 201, r.text


def test_unused_clients_make_room(
    app: Any, admin: Client, library: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(oauth, "MAX_CLIENTS", 5)
    with TestClient(app, base_url="http://localhost") as http:
        used = register(http)
        authorize(http, admin, library, used)
        for _ in range(10):
            register(http)
    with app.state.polica.database.session_factory() as db:
        ids = {c.client_id for c in db.query(OAuthClient)}
    assert len(ids) == 5
    assert used["client_id"] in ids


def _refresh(http: TestClient, client: dict[str, Any], token: str) -> Any:
    return http.post(
        "/token",
        data={
            "grant_type": "refresh_token",
            "refresh_token": token,
            "client_id": client["client_id"],
            "client_secret": client["client_secret"],
            "resource": RESOURCE,
        },
    )


def test_reused_refresh_token_ends_the_connection(app: Any, admin: Client, library: str) -> None:
    assert REDIRECT.startswith("https://")
    with TestClient(app, base_url="http://localhost") as http:
        client = register(http)
        first = authorize(http, admin, library, client)["refresh_token"]
        second = _refresh(http, client, first).json()
        # repeated at once (a lost answer): refused, but the connection stays
        assert _refresh(http, client, first).status_code == 400
        third = _refresh(http, client, second["refresh_token"])
        assert third.status_code == 200
        with app.state.polica.database.session_factory() as db:
            for row in db.query(McpToken).filter(McpToken.revoked_at.is_not(None)):
                row.revoked_at = utcnow() - timedelta(minutes=5)
            db.commit()
        assert _refresh(http, client, first).status_code == 400
        assert _refresh(http, client, third.json()["refresh_token"]).status_code == 400


def test_password_change_can_disconnect_apps(app: Any, admin: Client, library: str) -> None:
    def change(current: str, new: str, **extra: Any) -> None:
        r = admin.post(
            "/api/v1/auth/password", {"current_password": current, "new_password": new, **extra}
        )
        assert r.status_code == 204, r.text

    with TestClient(app, base_url="http://localhost") as http:
        mcp: Mcp = connect(http, admin, library)
        change(PASSWORD, "another long password")
        assert mcp.call("search_library")["total"] == 0
        change("another long password", PASSWORD, disconnect=True)
        r = http.post("/mcp", json={}, headers={"Authorization": f"Bearer {mcp.token}"})
        assert r.status_code == 401


# ---------------------------------------------------------------- cookies


@pytest.mark.parametrize(
    ("url", "secure"), [("https://books.example.org", True), ("http://nas:8080", False)]
)
def test_cookies_follow_the_public_address(url: str, secure: bool) -> None:
    assert Settings(public_url=url).cookie_secure is secure
    assert Settings(public_url=url, cookie_secure=True).cookie_secure is True
