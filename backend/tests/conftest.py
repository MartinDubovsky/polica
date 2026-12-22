"""Test fixtures: a migrated template database copied per test, an app with fake
metadata providers, and helpers for logged-in clients."""

import shutil
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from polica import migrate
from polica.app import create_app
from polica.config import Settings
from polica.metadata.http import SafeHttp
from polica.metadata.service import MetadataService

PASSWORD = "correct horse battery"
SETUP_CODE = "TEST-CODE"


def make_settings(root: Path) -> Settings:
    return Settings(
        data_dir=root / "data",
        backup_dir=root / "backups",
        library_dir=root / "library",
        dropin_dir=root / "dropin",
        log_to_file=False,
        cookie_secure=False,
        public_url="http://localhost",
        metadata_contact=None,
        google_books_api_key=None,
        obalky_knih_enabled=True,
        backup_enabled=False,
        setup_code=SETUP_CODE,
    )


@pytest.fixture(scope="session")
def template_db(tmp_path_factory: pytest.TempPathFactory) -> Path:
    root = tmp_path_factory.mktemp("template")
    settings = make_settings(root)
    settings.ensure_dirs()
    migrate.upgrade(settings)
    return settings.database_path


class FakeUpstream:
    """Routes for the fake metadata transport: URL substring -> response."""

    def __init__(self) -> None:
        self.routes: list[tuple[str, Callable[[httpx.Request], httpx.Response]]] = []
        self.requests: list[httpx.Request] = []

    def add(self, fragment: str, response: Callable[[httpx.Request], httpx.Response]) -> None:
        self.routes.append((fragment, response))

    def json(self, fragment: str, data: Any, status: int = 200) -> None:
        self.add(fragment, lambda r: httpx.Response(status, json=data))

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        for fragment, respond in self.routes:
            if fragment in str(request.url):
                return respond(request)
        return httpx.Response(404, json={})


@pytest.fixture
def upstream() -> FakeUpstream:
    return FakeUpstream()


@pytest.fixture
def settings(tmp_path: Path, template_db: Path) -> Settings:
    s = make_settings(tmp_path)
    s.ensure_dirs()
    shutil.copy(template_db, s.database_path)
    return s


@pytest.fixture
def app(settings: Settings, upstream: FakeUpstream) -> Any:
    http = SafeHttp(user_agent="test", timeout=5, transport=httpx.MockTransport(upstream.handler))
    return create_app(settings, metadata=MetadataService(settings, http=http))


class Client:
    """Test client that remembers the CSRF token of its session."""

    def __init__(self, app: Any) -> None:
        self.http = TestClient(app, base_url="http://localhost")
        self.csrf = ""
        self.user: dict[str, Any] = {}

    def _headers(self, extra: dict[str, str] | None) -> dict[str, str]:
        h = {"X-CSRF-Token": self.csrf} if self.csrf else {}
        h.update(extra or {})
        return h

    def get(self, url: str, **kw: Any) -> httpx.Response:
        return self.http.get(url, **kw)

    def post(
        self, url: str, json: Any = None, headers: dict[str, str] | None = None, **kw: Any
    ) -> httpx.Response:
        return self.http.post(url, json=json, headers=self._headers(headers), **kw)

    def patch(self, url: str, json: Any = None, **kw: Any) -> httpx.Response:
        return self.http.patch(url, json=json, headers=self._headers(None), **kw)

    def put(self, url: str, json: Any = None, **kw: Any) -> httpx.Response:
        return self.http.put(url, json=json, headers=self._headers(None), **kw)

    def delete(self, url: str, **kw: Any) -> httpx.Response:
        return self.http.delete(url, headers=self._headers(None), **kw)

    def login(self, email: str, password: str = PASSWORD) -> httpx.Response:
        r = self.http.post("/api/v1/auth/login", json={"email": email, "password": password})
        if r.status_code == 200:
            self.csrf = r.json()["csrf_token"]
            self.user = r.json()["user"]
        return r


@pytest.fixture
def client_factory(app: Any) -> Callable[[], Client]:
    return lambda: Client(app)


@pytest.fixture
def admin(client_factory: Callable[[], Client]) -> Client:
    """First user (instance admin), logged in."""
    c = client_factory()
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
    c.user = r.json()["user"]
    return c


@pytest.fixture
def library(admin: Client) -> str:
    r = admin.post("/api/v1/libraries", json={"name": "Domáca knižnica"})
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


def invite_and_register(
    owner: Client, client: Client, library_id: str, role: str, email: str
) -> Client:
    r = owner.post(f"/api/v1/libraries/{library_id}/invites", json={"role": role})
    assert r.status_code == 201, r.text
    token = r.json()["token"]
    r = client.post(
        "/api/v1/auth/register",
        json={
            "token": token,
            "email": email,
            "display_name": email.split("@")[0],
            "password": PASSWORD,
        },
    )
    assert r.status_code == 201, r.text
    client.csrf = r.json()["csrf_token"]
    client.user = r.json()["user"]
    return client


@pytest.fixture
def outsider(admin: Client, client_factory: Callable[[], Client]) -> Client:
    """A user who owns a different library and is not a member of ``library``."""
    other_owner_lib = admin.post("/api/v1/libraries", json={"name": "Iná"}).json()["id"]
    c = invite_and_register(
        admin, client_factory(), other_owner_lib, "editor", "outsider@example.org"
    )
    return c


def new_id() -> str:
    return str(uuid.uuid4())


@pytest.fixture
def http(app: Any) -> Iterator[TestClient]:
    """A client with the app's lifespan running (needed by the MCP session manager)."""
    with TestClient(app, base_url="http://localhost") as c:
        yield c
