"""Notifications: in-app list, email digest, test email, invitations by email."""

import smtplib
import uuid
from collections.abc import Callable
from datetime import date, timedelta
from email.message import EmailMessage
from typing import Any, ClassVar

import pytest

from polica import backups, jobs
from polica.config import Settings
from polica.db import Database
from polica.services import notifications, proposals
from polica.services.context import Actor, Ctx
from polica.services.proposals import ChangeIn
from tests.conftest import Client, invite_and_register
from tests.test_browse import _post, _setup
from tests.test_reading import _item, _people


class FakeSMTP:
    """Stands in for smtplib.SMTP; remembers what was sent."""

    outbox: ClassVar[list[EmailMessage]] = []
    fail: ClassVar[bool] = False

    def __init__(self, host: str, port: int, timeout: float = 0) -> None:
        self.host, self.port = host, port
        self.tls = False
        self.user: str | None = None

    def __enter__(self) -> "FakeSMTP":
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def starttls(self, context: Any = None) -> None:
        self.tls = True

    def login(self, user: str, password: str) -> None:
        self.user = user

    def send_message(self, msg: EmailMessage) -> None:
        if FakeSMTP.fail:
            raise smtplib.SMTPRecipientsRefused({})
        FakeSMTP.outbox.append(msg)


@pytest.fixture
def smtp(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> list[EmailMessage]:
    FakeSMTP.outbox = []
    FakeSMTP.fail = False
    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    settings.smtp_host = "smtp.example.org"
    settings.smtp_from = "Polica <polica@example.org>"
    settings.smtp_username = "polica@example.org"
    settings.smtp_password = "not-a-real-secret"
    return FakeSMTP.outbox


def _loan(c: Client, library: str, work_id: str, person_id: str, due: date) -> dict[str, Any]:
    item = _item(c, library, work_id)
    return _post(
        c,
        library,
        "loans",
        {
            "item_id": item["id"],
            "direction": "out",
            "person_id": person_id,
            "lent_on": str(due - timedelta(days=30)),
            "due_on": str(due),
        },
    )


def _propose(settings: Settings, user_id: str, library: str) -> None:
    db = Database(settings.database_url)
    with db.session_factory() as s:
        ctx = Ctx(db=s, actor=Actor(user_id=uuid.UUID(user_id), source="mcp"))
        proposals.propose(
            ctx,
            uuid.UUID(library),
            [ChangeIn(op="create", entity="creator", data={"name": "Nová Autorka"})],
            title="Nová autorka",
            client_name="Claude",
        )
        s.commit()
    db.dispose()


def test_in_app_notifications(admin: Client, library: str, settings: Settings) -> None:
    data = _setup(admin, library)
    p = _people(admin, library)
    today = date.today()
    _loan(admin, library, data["prince"]["id"], p["fero"]["id"], today - timedelta(days=2))
    _propose(settings, admin.user["id"], library)

    out = admin.get("/api/v1/notifications").json()
    assert out["email"] is False
    kinds = {n["kind"]: n for n in out["items"]}
    loan = kinds["loan_overdue"]
    assert loan["title"] == "Malý princ"
    assert loan["person"] == "Fero Sused"
    assert loan["path"].startswith(f"/l/{library}/works/")
    assert kinds["proposals"]["count"] == 1
    assert kinds["proposals"]["path"].startswith(f"/l/{library}/proposals/")

    # a failed backup shows up for the instance administrator
    backups._record(
        settings, lambda s: s.update(last_error="disk full", last_attempt="2026-12-14T03:30:00")
    )
    out = admin.get("/api/v1/notifications").json()
    failed = [n for n in out["items"] if n["kind"] == "backup_failed"]
    assert failed[0]["detail"] == "disk full"
    assert failed[0]["path"] == "/admin"


def test_roles_and_other_libraries(
    admin: Client,
    library: str,
    outsider: Client,
    client_factory: Callable[[], Client],
    settings: Settings,
) -> None:
    data = _setup(admin, library)
    p = _people(admin, library)
    _loan(admin, library, data["prince"]["id"], p["fero"]["id"], date.today() + timedelta(days=3))
    _propose(settings, admin.user["id"], library)
    backups._record(settings, lambda s: s.update(last_error="disk full", last_attempt="x"))

    # a member of another library sees nothing of this one
    assert outsider.get("/api/v1/notifications").json()["items"] == []

    # a viewer sees the loan reminders, not the proposals nor the server
    viewer = invite_and_register(admin, client_factory(), library, "viewer", "v@example.org")
    kinds = [n["kind"] for n in viewer.get("/api/v1/notifications").json()["items"]]
    assert kinds == ["loan_due"]

    # a manager also sees proposals
    manager = invite_and_register(admin, client_factory(), library, "manager", "m@example.org")
    kinds = sorted(n["kind"] for n in manager.get("/api/v1/notifications").json()["items"])
    assert kinds == ["loan_due", "proposals"]

    assert client_factory().get("/api/v1/notifications").status_code == 401


def test_email_digest_once(
    admin: Client,
    library: str,
    settings: Settings,
    smtp: list[EmailMessage],
    client_factory: Callable[[], Client],
) -> None:
    data = _setup(admin, library)
    p = _people(admin, library)
    loan = _loan(
        admin, library, data["prince"]["id"], p["fero"]["id"], date.today() + timedelta(days=3)
    )
    viewer = invite_and_register(admin, client_factory(), library, "viewer", "v@example.org")
    database = Database(settings.database_url)

    jobs.send_digests(settings, database)
    assert [m["To"] for m in smtp] == ["admin@example.org"]  # not the viewer
    body = smtp[0].get_content()
    assert "Malý princ" in body
    assert "Fero Sused" in body
    assert f"http://localhost/l/{library}/works/" in body
    assert smtp[0]["Subject"] == "Polica: čo potrebuje tvoju pozornosť"

    # nothing new: nothing sent
    jobs.send_digests(settings, database)
    assert len(smtp) == 1

    # the loan becomes overdue: reported again
    admin.patch(
        f"/api/v1/libraries/{library}/loans/{loan['id']}",
        json={"due_on": str(date.today() - timedelta(days=1)), "version": loan["version"]},
    )
    jobs.send_digests(settings, database)
    assert len(smtp) == 2
    assert "po termíne" in smtp[1].get_content()

    # turned off in the profile: no more emails
    r = admin.patch("/api/v1/auth/me", json={"email_notifications": False})
    assert r.json()["email_notifications"] is False
    _propose(settings, admin.user["id"], library)
    jobs.send_digests(settings, database)
    assert len(smtp) == 2
    assert viewer.user["email"] == "v@example.org"
    database.dispose()


def test_failed_email_is_retried(
    admin: Client, library: str, settings: Settings, smtp: list[EmailMessage]
) -> None:
    _propose(settings, admin.user["id"], library)
    database = Database(settings.database_url)
    FakeSMTP.fail = True
    jobs.send_digests(settings, database)
    assert smtp == []
    FakeSMTP.fail = False
    jobs.send_digests(settings, database)
    assert len(smtp) == 1
    assert "Nová autorka" in smtp[0].get_content()
    database.dispose()


def test_backup_failure_is_emailed_at_once(
    admin: Client, settings: Settings, smtp: list[EmailMessage]
) -> None:
    settings.backup_dir.rmdir()
    database = Database(settings.database_url)
    backups.run_scheduled(settings, lambda _: jobs.backup_failed(settings, database))
    assert len(smtp) == 1
    assert "záloha zlyhala" in smtp[0].get_content()
    database.dispose()


def test_mail_settings_and_test_message(
    admin: Client, outsider: Client, settings: Settings, smtp: list[EmailMessage]
) -> None:
    info = admin.get("/api/v1/admin/mail").json()
    assert info["configured"] is True
    assert info["password_set"] is True
    assert "password" not in info
    assert "not-a-real-secret" not in str(info)

    r = admin.post("/api/v1/admin/mail/test")
    assert r.status_code == 200
    assert r.json()["to"] == "admin@example.org"
    assert smtp[0]["To"] == "admin@example.org"
    assert smtp[0]["From"] == "Polica <polica@example.org>"

    FakeSMTP.fail = True
    r = admin.post("/api/v1/admin/mail/test")
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "mail_failed"

    assert outsider.get("/api/v1/admin/mail").status_code == 403
    assert outsider.post("/api/v1/admin/mail/test").status_code == 403


def test_invite_by_email(
    admin: Client, library: str, settings: Settings, smtp: list[EmailMessage]
) -> None:
    r = admin.post(
        f"/api/v1/libraries/{library}/invites",
        json={"role": "editor", "email": "friend@example.org"},
    )
    assert r.status_code == 201
    assert r.json()["emailed"] is True
    msg = smtp[0]
    assert msg["To"] == "friend@example.org"
    assert "Domáca knižnica" in msg["Subject"]
    assert r.json()["url"] in msg.get_content()

    # without an address nothing is sent
    r = admin.post(f"/api/v1/libraries/{library}/invites", json={"role": "viewer"})
    assert r.json()["emailed"] is False
    assert len(smtp) == 1


def test_no_email_without_smtp(admin: Client, library: str, settings: Settings) -> None:
    r = admin.post(
        f"/api/v1/libraries/{library}/invites",
        json={"role": "editor", "email": "friend@example.org"},
    )
    assert r.json()["emailed"] is False
    database = Database(settings.database_url)
    with database.session_factory() as db:
        assert notifications.send_digests(db, settings) == 0
    database.dispose()
    assert admin.get("/api/v1/admin/mail").json()["configured"] is False
