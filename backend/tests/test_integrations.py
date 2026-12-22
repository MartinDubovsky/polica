"""Integrations set in the UI by the instance administrator (book catalogues)."""

import shutil
import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from polica.app import create_app
from polica.config import Settings
from polica.metadata.http import SafeHttp
from polica.metadata.service import MetadataService
from tests.conftest import PASSWORD, SETUP_CODE, Client, FakeUpstream, invite_and_register

URL = "/api/v1/admin/integrations"
KEY = "AIzaTestKey-0123456789abcdef"


def _settings_without_catalogue_env(root: Path, template_db: Path) -> Settings:
    """Settings where nothing about the catalogues is given on the server."""
    s = Settings(
        data_dir=root / "data",
        backup_dir=root / "backups",
        library_dir=root / "library",
        dropin_dir=root / "dropin",
        log_to_file=False,
        cookie_secure=False,
        public_url="http://localhost",
        backup_enabled=False,
        setup_code=SETUP_CODE,
    )
    s.ensure_dirs()
    shutil.copy(template_db, s.database_path)
    return s


def _make(settings: Settings, upstream: FakeUpstream) -> Any:
    http = SafeHttp(user_agent="test", timeout=5, transport=httpx.MockTransport(upstream.handler))
    return create_app(settings, metadata=MetadataService(settings, http=http))


@pytest.fixture
def free_settings(tmp_path: Path, template_db: Path) -> Settings:
    return _settings_without_catalogue_env(tmp_path, template_db)


@pytest.fixture
def free_admin(free_settings: Settings, upstream: FakeUpstream) -> Client:
    c = Client(_make(free_settings, upstream))
    r = c.post(
        "/api/v1/setup",
        json={
            "email": "admin@example.org",
            "display_name": "Admin",
            "password": PASSWORD,
            "setup_code": SETUP_CODE,
        },
    )
    assert r.status_code == 201, r.text
    c.csrf = r.json()["csrf_token"]
    return c


def _by_key(body: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {s["key"]: s for s in body["settings"]}


def test_set_catalogues_in_the_ui(
    free_admin: Client, free_settings: Settings, upstream: FakeUpstream
) -> None:
    lib = free_admin.post("/api/v1/libraries", json={"name": "Knihy"}).json()["id"]
    s = _by_key(free_admin.get(URL).json())
    assert s["obalky_knih_enabled"] == {
        "key": "obalky_knih_enabled",
        "kind": "bool",
        "provider": "obalky_knih",
        "value": False,
        "source": "default",
        "is_set": True,
        "hint": None,
        "unreadable": False,
    }
    assert s["google_books_api_key"]["is_set"] is False
    enrich = f"/api/v1/libraries/{lib}/enrich/obalky-knih"
    assert free_admin.get(enrich).json()["enabled"] is False

    # switched on in the UI: in force at once, without a restart
    r = free_admin.patch(
        URL,
        json={
            "changes": {
                "obalky_knih_enabled": True,
                "google_books_api_key": f"  {KEY} ",
                "metadata_contact": "kniznica@example.org",
            }
        },
    )
    assert r.status_code == 200, r.text
    s = _by_key(r.json())
    assert s["obalky_knih_enabled"]["value"] is True
    assert s["obalky_knih_enabled"]["source"] == "ui"
    assert s["metadata_contact"]["value"] == "kniznica@example.org"
    key = s["google_books_api_key"]
    assert key["is_set"] is True
    assert key["value"] is None
    assert key["hint"] == "…cdef"
    assert KEY not in r.text
    assert free_admin.get(enrich).json()["enabled"] is True

    # the key is sent to Google Books, and stored only encrypted
    upstream.json("googleapis.com/books", {"items": []})
    free_admin.get(f"/api/v1/libraries/{lib}/metadata/isbn/9788055604107")
    google = [r for r in upstream.requests if "googleapis.com" in str(r.url)]
    assert google
    assert google[-1].url.params["key"] == KEY
    with sqlite3.connect(free_settings.database_path) as db:
        stored = dict(db.execute("SELECT key, value FROM instance_settings"))
    assert stored["google_books_api_key"].startswith("v1:")
    assert KEY not in stored["google_books_api_key"]
    assert stored["obalky_knih_enabled"] == "true"
    assert (free_settings.data_dir / "config" / "secret.key").stat().st_mode & 0o077 == 0

    # kept over a restart
    again = Client(_make(free_settings, upstream))
    assert again.login("admin@example.org").status_code == 200
    assert _by_key(again.get(URL).json())["google_books_api_key"]["hint"] == "…cdef"
    assert again.get(enrich).json()["enabled"] is True

    # cleared: back to the default
    r = free_admin.patch(
        URL, json={"changes": {"google_books_api_key": "", "obalky_knih_enabled": None}}
    )
    s = _by_key(r.json())
    assert s["google_books_api_key"]["is_set"] is False
    assert s["obalky_knih_enabled"]["source"] == "default"
    assert free_admin.get(enrich).json()["enabled"] is False


def test_invalid_values_and_lost_key(free_admin: Client, free_settings: Settings) -> None:
    for changes in (
        {"smtp_password": "x"},  # email stays in the server configuration
        {"unknown": True},
        {"obalky_knih_enabled": "yes"},
        {"metadata_contact": "a@b.org\r\nX-Evil: 1"},
        {"metadata_contact": "Ján (domov)"},
        {"google_books_api_key": "short"},
        {"google_books_api_key": "with space inside it"},
    ):
        r = free_admin.patch(URL, json={"changes": changes})
        assert r.status_code == 422, (changes, r.text)

    assert free_admin.patch(URL, json={"changes": {"google_books_api_key": KEY}}).status_code == 200
    # restored on another server without the key file: the key reads as lost
    key_file = free_settings.data_dir / "config" / "secret.key"
    key_file.write_bytes(b"\x01" * 32)
    restarted = Client(_make(free_settings, FakeUpstream()))
    assert restarted.login("admin@example.org").status_code == 200
    key = _by_key(restarted.get(URL).json())["google_books_api_key"]
    assert key["unreadable"] is True
    assert key["is_set"] is False
    # entering it again fixes it
    r = restarted.patch(URL, json={"changes": {"google_books_api_key": KEY}})
    assert _by_key(r.json())["google_books_api_key"]["unreadable"] is False


def test_settings_given_on_the_server_cannot_be_changed(admin: Client) -> None:
    # the test settings give obalky_knih_enabled and the contact explicitly
    s = _by_key(admin.get(URL).json())
    assert s["obalky_knih_enabled"]["source"] == "env"
    assert s["google_books_enabled"]["source"] == "default"
    r = admin.patch(URL, json={"changes": {"obalky_knih_enabled": False}})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "set_on_server"
    # nothing of the request was applied
    r = admin.patch(
        URL, json={"changes": {"google_books_enabled": False, "metadata_contact": "a@b.org"}}
    )
    assert r.status_code == 409
    assert _by_key(admin.get(URL).json())["google_books_enabled"]["value"] is True


def test_check_connection(admin: Client, upstream: FakeUpstream) -> None:
    upstream.json(
        "openlibrary.org/api/books",
        {
            "ISBN:9780141036144": {
                "title": "Nineteen Eighty-Four",
                "authors": [{"name": "George Orwell"}],
            }
        },
    )
    upstream.json("googleapis.com/books", {"error": {"message": "API key not valid"}}, 400)
    r = admin.post(f"{URL}/open_library/check")
    assert r.json() == {"ok": True, "found": True, "error": None}
    r = admin.post(f"{URL}/google_books/check")
    assert r.json() == {"ok": False, "found": False, "error": "HTTP 400"}
    r = admin.post(f"{URL}/obalky_knih/check")  # unregistered address: nothing found
    assert r.json() == {"ok": True, "found": False, "error": None}
    assert admin.post(f"{URL}/smtp/check").status_code == 422


def test_only_the_instance_administrator(
    admin: Client, library: str, client_factory: Callable[[], Client]
) -> None:
    manager = invite_and_register(
        admin, client_factory(), library, "manager", "spravca@example.org"
    )
    assert manager.get(URL).status_code == 403
    assert manager.patch(URL, json={"changes": {"google_books_enabled": False}}).status_code == 403
    assert manager.post(f"{URL}/open_library/check").status_code == 403
    anonymous = client_factory()
    assert anonymous.get(URL).status_code == 401
