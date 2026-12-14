"""Backups: create, verify, download, rotate, schedule and access."""

import asyncio
import io
import json
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from polica import backups
from polica.config import Settings
from tests.conftest import Client


def _put_media(settings: Settings) -> Path:
    path = settings.media_dir / "cover" / "ab" / "ab12.webp"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"RIFF-not-really-webp")
    return path


def test_backup_create_verify_download_delete(
    admin: Client, library: str, settings: Settings
) -> None:
    _put_media(settings)
    r = admin.post("/api/v1/admin/backups")
    assert r.status_code == 201, r.text
    made = r.json()
    assert made["kind"] == "manual"
    assert made["verification"]["ok"] is True
    name = made["name"]

    listing = admin.get("/api/v1/admin/backups").json()
    assert listing["available"] is True
    assert [b["name"] for b in listing["items"]] == [name]
    assert listing["settings"]["keep_daily"] == 7

    r = admin.get(f"/api/v1/admin/backups/{name}")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
        names = zf.namelist()
        manifest = json.loads(zf.read("manifest.json"))
    assert "polica.db" in names
    assert "media/cover/ab/ab12.webp" in names
    assert manifest["format"] == 1
    assert manifest["files"] == 1

    r = admin.post(f"/api/v1/admin/backups/{name}/verify")
    assert r.status_code == 200
    assert r.json()["verification"]["ok"] is True

    assert admin.delete(f"/api/v1/admin/backups/{name}").status_code == 204
    assert admin.get("/api/v1/admin/backups").json()["items"] == []


def test_damaged_backup_fails_verification(admin: Client, settings: Settings) -> None:
    name = admin.post("/api/v1/admin/backups").json()["name"]
    path = settings.backup_dir / name
    data = bytearray(path.read_bytes())
    # flip bytes in the middle of the compressed database
    middle = len(data) // 2
    data[middle : middle + 16] = bytes(b ^ 0xFF for b in data[middle : middle + 16])
    path.write_bytes(bytes(data))
    r = admin.post(f"/api/v1/admin/backups/{name}/verify")
    assert r.status_code == 200
    assert r.json()["verification"]["ok"] is False


def test_two_backups_in_one_second(settings: Settings) -> None:
    first = backups.create(settings, "manual")
    second = backups.create(settings, "manual")
    assert first.name != second.name
    assert len(backups.list_backups(settings)) == 2


def test_backup_names_are_checked(admin: Client, settings: Settings) -> None:
    (settings.backup_dir / "notes.txt").write_text("not a backup")
    for name in ("notes.txt", "..%2Fdata%2Fpolica.db", "polica-20261214T000000Z-auto.zip"):
        assert admin.get(f"/api/v1/admin/backups/{name}").status_code == 404
        assert admin.delete(f"/api/v1/admin/backups/{name}").status_code == 404
    assert (settings.backup_dir / "notes.txt").exists()


def test_only_the_instance_admin(admin: Client, library: str, outsider: Client) -> None:
    name = admin.post("/api/v1/admin/backups").json()["name"]
    assert outsider.get("/api/v1/admin/backups").status_code == 403
    assert outsider.post("/api/v1/admin/backups").status_code == 403
    assert outsider.get(f"/api/v1/admin/backups/{name}").status_code == 403
    assert outsider.post(f"/api/v1/admin/backups/{name}/verify").status_code == 403
    assert outsider.delete(f"/api/v1/admin/backups/{name}").status_code == 403


def test_unavailable_target(admin: Client, settings: Settings) -> None:
    settings.backup_dir.rmdir()
    listing = admin.get("/api/v1/admin/backups").json()
    assert listing["available"] is False
    r = admin.post("/api/v1/admin/backups")
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "backup_failed"


def test_scheduled_run_records_failure_and_success(settings: Settings) -> None:
    failures: list[str] = []
    settings.backup_dir.rmdir()
    assert backups.run_scheduled(settings, failures.append) is None
    assert failures
    assert "not available" in failures[0]
    assert backups.read_status(settings)["last_error"]

    settings.backup_dir.mkdir()
    made = backups.run_scheduled(settings, failures.append)
    assert made is not None
    assert made.kind == "auto"
    status = backups.read_status(settings)
    assert status["last_error"] is None
    assert status["last_backup"] == made.name
    assert status["verified"][made.name]["ok"] is True


def _fake(kind: backups.Kind, when: datetime) -> backups.Backup:
    stamp = when.strftime("%Y%m%dT%H%M%SZ")
    name = (
        f"polica-pre-migration-{stamp}.db"
        if kind == "pre-migration"
        else f"polica-{stamp}-{kind}.zip"
    )
    return backups.Backup(name, kind, when, 1, Path(name))


def test_rotation_keeps_daily_weekly_monthly(settings: Settings) -> None:
    start = datetime(2026, 12, 14, 3, 30, tzinfo=UTC)
    autos = [_fake("auto", start - timedelta(days=d)) for d in range(400)]
    manual = [_fake("manual", start - timedelta(days=d)) for d in range(0, 400, 50)]
    migrations = [_fake("pre-migration", start - timedelta(days=d)) for d in range(8)]
    doomed = {b.name for b in backups.to_delete(autos + manual + migrations, settings)}
    kept = [b for b in autos if b.name not in doomed]
    # 7 daily + older weekly ones + older monthly ones; never more than 7 + 4 + 12
    assert autos[0] in kept
    assert all(b in kept for b in autos[:7])
    assert 7 + 3 <= len(kept) <= 7 + 4 + 12
    assert min(b.created_at for b in kept) > start - timedelta(days=366)
    assert not any(b.name in doomed for b in manual)
    assert sum(1 for b in migrations if b.name in doomed) == 3


def test_schedule(settings: Settings) -> None:
    s = settings.model_copy(update={"timezone": "Europe/Bratislava", "backup_time": "03:30"})
    # 14 Dec 2026, 10:00 in Bratislava (UTC+1) -> next run tomorrow 03:30 local = 02:30 UTC
    now = datetime(2026, 12, 14, 9, 0, tzinfo=UTC)
    assert backups.next_run(s, now) == datetime(2026, 12, 15, 2, 30, tzinfo=UTC)
    assert backups.next_run(s, datetime(2026, 12, 14, 1, 0, tzinfo=UTC)) == datetime(
        2026, 12, 14, 2, 30, tzinfo=UTC
    )
    # no success yet and today's time has passed: catch up after start
    assert backups.missed(s, now) is True
    backups._record(s, lambda st: st.update(last_success=now.isoformat()))
    assert backups.missed(s, now) is False


def test_settings_are_validated(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="unknown time zone"):
        Settings(data_dir=tmp_path, timezone="Mars/Olympus")
    with pytest.raises(ValueError, match="HH:MM"):
        Settings(data_dir=tmp_path, backup_time="25:00")


def test_scheduler_catches_up(settings: Settings) -> None:
    async def run() -> None:
        task = asyncio.create_task(backups.scheduler(settings, catch_up_delay=0))
        for _ in range(200):
            await asyncio.sleep(0.05)
            if backups.read_status(settings).get("last_success"):
                break
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(run())
    assert backups.read_status(settings)["last_success"]
    assert [b.kind for b in backups.list_backups(settings)] == ["auto"]
