from collections.abc import Callable

from tests.conftest import Client


def test_health_and_version(client_factory: Callable[[], Client]) -> None:
    c = client_factory()
    r = c.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert c.get("/api/v1/version").json()["version"] == "dev"


def test_security_headers(client_factory: Callable[[], Client]) -> None:
    r = client_factory().get("/api/v1/health")
    assert "default-src 'self'" in r.headers["content-security-policy"]
    assert "script-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert r.headers["cache-control"] == "no-store"
    assert r.headers["x-request-id"]


def test_changelog(client_factory: Callable[[], Client]) -> None:
    c = client_factory()
    for lang in ("sk", "en", "de", "es"):
        r = c.get(f"/api/v1/changelog?lang={lang}")
        assert r.status_code == 200
        assert r.json()["markdown"].startswith("#")
    assert c.get("/api/v1/changelog?lang=xx").status_code == 422


def test_unknown_api_path(client_factory: Callable[[], Client]) -> None:
    r = client_factory().get("/api/v1/nope")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"


def test_api_docs_hidden_by_default(client_factory: Callable[[], Client]) -> None:
    assert client_factory().get("/api/docs").status_code == 404
