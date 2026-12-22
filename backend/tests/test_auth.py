from collections.abc import Callable

from tests.conftest import PASSWORD, SETUP_CODE, Client


def test_setup_only_once(client_factory: Callable[[], Client]) -> None:
    c = client_factory()
    assert c.get("/api/v1/setup").json() == {"needs_setup": True}
    body = {
        "email": "a@example.org",
        "display_name": "A",
        "password": PASSWORD,
        "setup_code": SETUP_CODE,
    }
    r = c.post("/api/v1/setup", json=body)
    assert r.status_code == 201
    assert r.json()["user"]["is_instance_admin"] is True
    assert c.get("/api/v1/setup").json() == {"needs_setup": False}
    r = client_factory().post("/api/v1/setup", json={**body, "email": "b@example.org"})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "already_set_up"


def test_password_policy(client_factory: Callable[[], Client]) -> None:
    r = client_factory().post(
        "/api/v1/setup",
        json={
            "email": "a@example.org",
            "display_name": "A",
            "password": "short",
            "setup_code": SETUP_CODE,
        },
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "password_too_short"


def test_session_cookie_flags(client_factory: Callable[[], Client]) -> None:
    c = client_factory()
    r = c.post(
        "/api/v1/setup",
        json={
            "email": "a@example.org",
            "display_name": "A",
            "password": PASSWORD,
            "setup_code": SETUP_CODE,
        },
    )
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie


def test_login_logout(admin: Client, client_factory: Callable[[], Client]) -> None:
    c = client_factory()
    assert c.login("admin@example.org", "wrong password!").status_code == 401
    assert c.login("ADMIN@example.org").status_code == 200
    assert c.get("/api/v1/auth/session").json()["user"]["email"] == "admin@example.org"
    assert c.post("/api/v1/auth/logout").status_code == 204
    assert c.get("/api/v1/auth/session").json() is None


def test_login_lockout(admin: Client, client_factory: Callable[[], Client]) -> None:
    c = client_factory()
    for _ in range(5):
        assert c.login("admin@example.org", "wrong password!").status_code == 401
    r = c.login("admin@example.org")  # correct password, but locked
    assert r.status_code == 429


def test_unknown_user_same_error(admin: Client, client_factory: Callable[[], Client]) -> None:
    r = client_factory().login("nobody@example.org")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "invalid_credentials"


def test_csrf_required(admin: Client) -> None:
    r = admin.http.post("/api/v1/libraries", json={"name": "X"})  # no CSRF header
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "csrf"
    r = admin.http.post("/api/v1/libraries", json={"name": "X"}, headers={"X-CSRF-Token": "bad"})
    assert r.status_code == 403
    assert admin.post("/api/v1/libraries", json={"name": "X"}).status_code == 201


def test_cross_origin_rejected(admin: Client) -> None:
    r = admin.post(
        "/api/v1/libraries", json={"name": "X"}, headers={"Origin": "https://evil.example"}
    )
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "bad_origin"


def test_requires_login(client_factory: Callable[[], Client]) -> None:
    r = client_factory().get("/api/v1/libraries")
    assert r.status_code == 401


def test_change_password_ends_other_sessions(
    admin: Client, client_factory: Callable[[], Client]
) -> None:
    other = client_factory()
    assert other.login("admin@example.org").status_code == 200
    r = admin.post(
        "/api/v1/auth/password",
        json={"current_password": PASSWORD, "new_password": "another long password"},
    )
    assert r.status_code == 204
    assert other.get("/api/v1/auth/session").json() is None
    assert admin.get("/api/v1/auth/session").json() is not None
    assert client_factory().login("admin@example.org", "another long password").status_code == 200


def test_sessions_list_and_end(admin: Client, client_factory: Callable[[], Client]) -> None:
    other = client_factory()
    other.login("admin@example.org")
    sessions = admin.get("/api/v1/auth/sessions").json()
    assert len(sessions) == 2
    foreign = next(s for s in sessions if not s["current"])
    assert admin.delete(f"/api/v1/auth/sessions/{foreign['id']}").status_code == 204
    assert other.get("/api/v1/auth/session").json() is None


def test_profile_update(admin: Client) -> None:
    r = admin.patch("/api/v1/auth/me", json={"locale": "de", "theme": "dark"})
    assert r.status_code == 200
    assert r.json()["locale"] == "de"
    assert admin.patch("/api/v1/auth/me", json={"locale": "xx"}).status_code == 422
    assert admin.patch("/api/v1/auth/me", json={"timezone": "Mars/Base"}).status_code == 422
