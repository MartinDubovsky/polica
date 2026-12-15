import base64
import hashlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from polica.app import create_app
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


def test_spa_serving(settings: Any, upstream: Any, tmp_path: Path) -> None:
    static = tmp_path / "static"
    (static / "_app" / "immutable").mkdir(parents=True)
    script = "\n\t\t\tstart();\n\t\t"
    (static / "index.html").write_text(f"<html><script>{script}</script></html>")
    (static / "_app" / "immutable" / "app.js").write_text("export {}")
    (static / "_app" / "version.json").write_text('{"version":"1"}')
    (static / "robots.txt").write_text("User-agent: *")
    (tmp_path / "secret.txt").write_text("nope")
    settings.static_dir = static
    http = TestClient(create_app(settings))

    r = http.get("/library/123")  # client-side route
    assert r.status_code == 200
    assert "start();" in r.text
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    assert f"script-src 'self' 'sha256-{digest}'" in r.headers["content-security-policy"]
    assert r.headers["cache-control"] == "no-cache"

    r = http.get("/_app/immutable/app.js")
    assert r.status_code == 200
    assert "immutable" in r.headers["cache-control"]
    r = http.get("/_app/version.json")  # read by the SPA to notice a new deployment
    assert r.json() == {"version": "1"}
    assert r.headers["cache-control"] == "no-cache"
    assert http.get("/robots.txt").text == "User-agent: *"
    assert "nope" not in http.get("/..%2Fsecret.txt").text
    assert http.get("/api/v1/nothing").json()["error"]["code"] == "not_found"
