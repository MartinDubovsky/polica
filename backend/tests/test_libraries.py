from collections.abc import Callable

from polica.api.entities import COLLECTIONS
from tests.conftest import Client, invite_and_register, new_id


def test_create_and_list(admin: Client, library: str) -> None:
    libs = admin.get("/api/v1/libraries").json()
    assert [lib["role"] for lib in libs] == ["owner"]
    people = admin.get(f"/api/v1/libraries/{library}/people").json()["items"]
    assert [p["name"] for p in people] == ["Admin"]
    assert people[0]["kind"] == "household"


def test_invite_flow(admin: Client, library: str, client_factory: Callable[[], Client]) -> None:
    r = admin.post(f"/api/v1/libraries/{library}/invites", json={"role": "editor"})
    token = r.json()["token"]
    assert r.json()["url"].endswith(f"/invite/{token}")
    info = client_factory().get(f"/api/v1/invites/{token}").json()
    assert info["library_name"] == "Domáca knižnica"

    member = client_factory()
    reg = member.post(
        "/api/v1/auth/register",
        json={
            "token": token,
            "email": "jana@example.org",
            "display_name": "Jana",
            "password": "correct horse battery",
        },
    )
    assert reg.status_code == 201
    member.csrf = reg.json()["csrf_token"]
    assert member.get(f"/api/v1/libraries/{library}").json()["role"] == "editor"

    # single use
    again = client_factory().post(
        "/api/v1/auth/register",
        json={
            "token": token,
            "email": "x@example.org",
            "display_name": "X",
            "password": "correct horse battery",
        },
    )
    assert again.status_code == 404


def test_open_registration_disabled(client_factory: Callable[[], Client], admin: Client) -> None:
    r = client_factory().post(
        "/api/v1/auth/register",
        json={
            "token": "nope",
            "email": "x@example.org",
            "display_name": "X",
            "password": "correct horse battery",
        },
    )
    assert r.status_code == 404


def test_roles(admin: Client, library: str, client_factory: Callable[[], Client]) -> None:
    viewer = invite_and_register(admin, client_factory(), library, "viewer", "v@example.org")
    editor = invite_and_register(admin, client_factory(), library, "editor", "e@example.org")
    manager = invite_and_register(admin, client_factory(), library, "manager", "m@example.org")

    # viewer cannot write
    r = viewer.post(f"/api/v1/libraries/{library}/rooms", json={"name": "Obývačka"})
    assert r.status_code == 403
    assert (
        editor.post(f"/api/v1/libraries/{library}/rooms", json={"name": "Obývačka"}).status_code
        == 201
    )

    # editor cannot invite, manager can invite editors but not managers
    assert (
        editor.post(f"/api/v1/libraries/{library}/invites", json={"role": "viewer"}).status_code
        == 403
    )
    assert (
        manager.post(f"/api/v1/libraries/{library}/invites", json={"role": "editor"}).status_code
        == 201
    )
    assert (
        manager.post(f"/api/v1/libraries/{library}/invites", json={"role": "manager"}).status_code
        == 403
    )

    # manager cannot change the owner, owner can promote
    owner_id = admin.user["id"]
    r = manager.put(f"/api/v1/libraries/{library}/members/{owner_id}/role", json={"role": "viewer"})
    assert r.status_code == 403
    r = admin.put(
        f"/api/v1/libraries/{library}/members/{viewer.user['id']}/role", json={"role": "editor"}
    )
    assert r.status_code == 204

    # owner cannot leave without transfer
    assert admin.delete(f"/api/v1/libraries/{library}/members/{owner_id}").status_code == 409
    assert (
        admin.post(
            f"/api/v1/libraries/{library}/transfer-ownership", json={"user_id": manager.user["id"]}
        ).status_code
        == 204
    )
    assert admin.get(f"/api/v1/libraries/{library}").json()["role"] == "manager"


def test_non_member_sees_nothing(admin: Client, library: str, outsider: Client) -> None:
    """IDOR: every library endpoint hides foreign libraries (404, not 403)."""
    assert outsider.get(f"/api/v1/libraries/{library}").status_code == 404
    assert outsider.get(f"/api/v1/libraries/{library}/members").status_code == 404
    assert outsider.get(f"/api/v1/libraries/{library}/history").status_code == 404
    for collection in COLLECTIONS.values():
        assert outsider.get(f"/api/v1/libraries/{library}/{collection}").status_code == 404
        assert (
            outsider.get(f"/api/v1/libraries/{library}/{collection}/{new_id()}").status_code == 404
        )
    assert (
        outsider.post(f"/api/v1/libraries/{library}/rooms", json={"name": "x"}).status_code == 404
    )


def test_foreign_record_through_own_library(admin: Client, library: str, outsider: Client) -> None:
    """IDOR: a record of library A cannot be reached via library B's URL."""
    room = admin.post(f"/api/v1/libraries/{library}/rooms", json={"name": "Obývačka"}).json()
    other_lib = outsider.get("/api/v1/libraries").json()[0]["id"]
    assert outsider.get(f"/api/v1/libraries/{other_lib}/rooms/{room['id']}").status_code == 404
    # nor referenced from it
    r = outsider.post(
        f"/api/v1/libraries/{other_lib}/bookcases", json={"name": "Regál", "room_id": room["id"]}
    )
    assert r.status_code == 422
    assert r.json()["error"]["details"]["field"] == "room_id"


def test_delete_library(admin: Client, library: str) -> None:
    assert admin.delete(f"/api/v1/libraries/{library}").status_code == 204
    assert admin.get(f"/api/v1/libraries/{library}").status_code == 404
