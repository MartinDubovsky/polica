"""Backups of the whole instance: a consistent database snapshot and the media.

A backup is one ZIP file in the backup directory, readable without Polica:

    polica-20261214T033000Z-auto.zip
        manifest.json   format, version, time, kind, file count, database checksum
        polica.db       SQLite online-backup snapshot
        media/...       covers, photos and page photos (stored, not compressed)
        library/...     ebook and audiobook files, only when configured

Restoring: stop the container, move the old ``/data/polica.db`` aside, unzip
``polica.db`` and ``media/`` into ``/data`` and start it again.

Automatic backups run once a day and are rotated (daily, weekly, monthly);
manual backups are kept until deleted. The database copies made before a
migration (``polica-pre-migration-*.db``) are listed too and the newest few are
kept. Backup state (last success, last error, verification results) lives in a
small JSON file in the data directory, so it survives an unavailable target.
"""

import asyncio
import contextlib
import hashlib
import json
import logging
import re
import shutil
import sqlite3
import tempfile
import threading
import zipfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any, Literal
from zoneinfo import ZoneInfo

from polica.config import Settings
from polica.db import utcnow
from polica.version import get_version

log = logging.getLogger(__name__)

FORMAT = 1
Kind = Literal["auto", "manual", "pre-migration"]
KEEP_PRE_MIGRATION = 5
STATUS_FILE = "backup-status.json"

_ZIP_NAME = re.compile(r"^polica-(\d{8}T\d{6}Z)-(auto|manual)\.zip$")
_DB_NAME = re.compile(r"^polica-(pre-migration)-(\d{8}T\d{6}Z)\.db$")
_STAMP = "%Y%m%dT%H%M%SZ"
# Already compressed: storing them again with deflate only costs time.
_STORED_SUFFIXES = {
    ".webp",
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".epub",
    ".pdf",
    ".mp3",
    ".m4a",
    ".m4b",
}

_lock = threading.Lock()


class BackupError(Exception):
    """A backup could not be made, read or verified."""


class BackupBusy(BackupError):
    """Another backup is running."""


@dataclass(frozen=True)
class Backup:
    name: str
    kind: Kind
    created_at: datetime
    size: int
    path: Path


@dataclass(frozen=True)
class Verification:
    ok: bool
    checked_at: datetime
    message: str
    files: int = 0


# --- listing -------------------------------------------------------------------------


def parse_name(name: str) -> tuple[Kind, datetime] | None:
    if m := _ZIP_NAME.match(name):
        kind: Kind = "auto" if m.group(2) == "auto" else "manual"
        return kind, datetime.strptime(m.group(1), _STAMP).replace(tzinfo=UTC)
    if m := _DB_NAME.match(name):
        return "pre-migration", datetime.strptime(m.group(2), _STAMP).replace(tzinfo=UTC)
    return None


def list_backups(settings: Settings) -> list[Backup]:
    """Backups in the backup directory, newest first. Other files are ignored."""
    directory = settings.backup_dir
    if not directory.is_dir():
        raise BackupError(f"backup directory {directory} is not available")
    found: list[Backup] = []
    for path in directory.iterdir():
        parsed = parse_name(path.name)
        if parsed is None or not path.is_file() or path.is_symlink():
            continue
        kind, created = parsed
        found.append(Backup(path.name, kind, created, path.stat().st_size, path))
    found.sort(key=lambda b: (b.created_at, b.name), reverse=True)
    return found


def find(settings: Settings, name: str) -> Backup:
    """A backup by its file name; anything that is not a backup name is refused."""
    if parse_name(name) is None:
        raise FileNotFoundError(name)
    for backup in list_backups(settings):
        if backup.name == name:
            return backup
    raise FileNotFoundError(name)


# --- creating ------------------------------------------------------------------------


def _files(root: Path, prefix: str) -> Iterator[tuple[Path, str]]:
    """Regular files under ``root`` with their archive names; symlinks are skipped."""
    if not root.is_dir():
        return
    for path in sorted(root.rglob("*")):
        if path.is_symlink() or not path.is_file():
            continue
        yield path, f"{prefix}/{path.relative_to(root).as_posix()}"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def create(settings: Settings, kind: Literal["auto", "manual"]) -> Backup:
    """Write a new backup. Raises :class:`BackupBusy` while another one runs."""
    if not _lock.acquire(blocking=False):
        raise BackupBusy("another backup is running")
    try:
        return _create(settings, kind)
    finally:
        _lock.release()


def _create(settings: Settings, kind: Literal["auto", "manual"]) -> Backup:
    directory = settings.backup_dir
    if not directory.is_dir():
        raise BackupError(f"backup directory {directory} is not available")
    if not settings.database_path.exists():
        raise BackupError("there is no database yet")
    created = utcnow().replace(microsecond=0)
    name = f"polica-{created.strftime(_STAMP)}-{kind}.zip"
    while (directory / name).exists():  # two backups within one second
        created += timedelta(seconds=1)
        name = f"polica-{created.strftime(_STAMP)}-{kind}.zip"
    target = directory / name
    partial = directory / f".{name}.partial"
    with tempfile.TemporaryDirectory(dir=directory, prefix=".polica-backup-") as tmp:
        snapshot = Path(tmp) / "polica.db"
        with (
            contextlib.closing(sqlite3.connect(settings.database_path)) as source,
            contextlib.closing(sqlite3.connect(snapshot)) as copy,
        ):
            source.backup(copy)
        files = list(_files(settings.media_dir, "media"))
        if settings.backup_include_library:
            # not the files still waiting to be taken in
            files += [
                (path, name)
                for path, name in _files(settings.library_dir, "library")
                if not name.startswith("library/.")
            ]
        manifest = {
            "format": FORMAT,
            "app": "polica",
            "version": get_version(),
            "created_at": created.isoformat(),
            "kind": kind,
            "database": {"name": "polica.db", "sha256": _sha256(snapshot)},
            "files": len(files),
            "includes_library": settings.backup_include_library,
        }
        try:
            with zipfile.ZipFile(partial, "w", allowZip64=True) as zf:
                zf.writestr("manifest.json", json.dumps(manifest, indent=2), zipfile.ZIP_DEFLATED)
                zf.write(snapshot, "polica.db", zipfile.ZIP_DEFLATED)
                for path, arcname in files:
                    method = (
                        zipfile.ZIP_STORED
                        if path.suffix.lower() in _STORED_SUFFIXES
                        else zipfile.ZIP_DEFLATED
                    )
                    zf.write(path, arcname, method)
            partial.replace(target)
        except BaseException:
            partial.unlink(missing_ok=True)
            raise
    log.info("backup written", extra={"backup": name, "files": len(files)})
    return Backup(name, kind, created, target.stat().st_size, target)


# --- verifying -----------------------------------------------------------------------


def verify(settings: Settings, name: str) -> Verification:
    """Test a restore: check every file's checksum, unpack the database into a
    temporary directory and run SQLite's integrity check on it."""
    backup = find(settings, name)
    checked = utcnow().replace(microsecond=0)
    try:
        result = _verify(backup, settings)
    except (BackupError, OSError, zipfile.BadZipFile, sqlite3.Error, ValueError) as e:
        result = Verification(False, checked, str(e) or type(e).__name__)
    _record(settings, lambda s: s.setdefault("verified", {}).__setitem__(name, _dump(result)))
    log.info(
        "backup verified" if result.ok else "backup verification failed",
        extra={"backup": name, "detail": result.message},
    )
    return result


def _verify(backup: Backup, settings: Settings) -> Verification:
    checked = utcnow().replace(microsecond=0)
    with tempfile.TemporaryDirectory(dir=settings.backup_dir, prefix=".polica-verify-") as tmp:
        db = Path(tmp) / "polica.db"
        files = 0
        if backup.kind == "pre-migration":
            shutil.copyfile(backup.path, db)
        else:
            with zipfile.ZipFile(backup.path) as zf:
                bad = zf.testzip()
                if bad is not None:
                    raise BackupError(f"damaged file in the backup: {bad}")
                names = zf.namelist()
                if "manifest.json" not in names or "polica.db" not in names:
                    raise BackupError("the backup has no manifest or database")
                manifest = json.loads(zf.read("manifest.json"))
                if manifest.get("format") != FORMAT:
                    raise BackupError(f"unknown backup format {manifest.get('format')}")
                files = sum(1 for n in names if n.startswith(("media/", "library/")))
                if files != manifest.get("files"):
                    raise BackupError("the number of files does not match the manifest")
                with zf.open("polica.db") as src, db.open("wb") as dst:
                    shutil.copyfileobj(src, dst, 1 << 20)
                if _sha256(db) != manifest["database"]["sha256"]:
                    raise BackupError("the database checksum does not match")
        with contextlib.closing(sqlite3.connect(f"file:{db}?mode=ro", uri=True)) as conn:
            check = conn.execute("PRAGMA integrity_check").fetchone()
            if not check or check[0] != "ok":
                raise BackupError(f"database integrity check failed: {check}")
            revision = conn.execute("SELECT version_num FROM alembic_version").fetchone()
            if not revision:
                raise BackupError("the database has no schema version")
            users = conn.execute("SELECT count(*) FROM users").fetchone()[0]
    return Verification(True, checked, f"schema {revision[0]}, {users} accounts", files)


# --- rotation ------------------------------------------------------------------------


def to_delete(backups: list[Backup], settings: Settings) -> list[Backup]:
    """Automatic backups beyond the daily/weekly/monthly limits, and old
    pre-migration copies. Manual backups are never deleted automatically."""
    autos = [b for b in backups if b.kind == "auto"]
    autos.sort(key=lambda b: b.created_at, reverse=True)
    keep: set[str] = set()
    days: set[date] = set()
    weeks: set[tuple[int, int]] = set()
    months: set[tuple[int, int]] = set()
    for b in autos:
        day = b.created_at.date()
        week = day.isocalendar()[:2]
        month = (day.year, day.month)
        if len(days) < settings.backup_keep_daily and day not in days:
            days.add(day)
            keep.add(b.name)
        if len(weeks) < settings.backup_keep_weekly and week not in weeks:
            weeks.add(week)
            keep.add(b.name)
        if len(months) < settings.backup_keep_monthly and month not in months:
            months.add(month)
            keep.add(b.name)
    if autos:
        keep.add(autos[0].name)  # never the newest one
    old = [b for b in autos if b.name not in keep]
    migrations = sorted(
        (b for b in backups if b.kind == "pre-migration"),
        key=lambda b: b.created_at,
        reverse=True,
    )
    return old + migrations[KEEP_PRE_MIGRATION:]


def rotate(settings: Settings) -> list[str]:
    removed = []
    for b in to_delete(list_backups(settings), settings):
        b.path.unlink(missing_ok=True)
        removed.append(b.name)
    if removed:
        log.info("old backups removed", extra={"backups": removed})
        _record(settings, lambda s: [s.get("verified", {}).pop(n, None) for n in removed])
    return removed


def delete(settings: Settings, name: str) -> None:
    backup = find(settings, name)
    backup.path.unlink()
    _record(settings, lambda s: s.get("verified", {}).pop(name, None))
    log.info("backup deleted", extra={"backup": name})


# --- state ---------------------------------------------------------------------------


def _dump(v: Verification) -> dict[str, Any]:
    return {"ok": v.ok, "checked_at": v.checked_at.isoformat(), "message": v.message}


def _status_path(settings: Settings) -> Path:
    return settings.data_dir / STATUS_FILE


def read_status(settings: Settings) -> dict[str, Any]:
    try:
        data = json.loads(_status_path(settings).read_text(encoding="utf-8"))
    except OSError, ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _record(settings: Settings, change: Callable[[dict[str, Any]], object]) -> None:
    status = read_status(settings)
    change(status)
    path = _status_path(settings)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(status, indent=2), encoding="utf-8")
    tmp.replace(path)


def verification(settings: Settings, name: str) -> Verification | None:
    raw = read_status(settings).get("verified", {}).get(name)
    if not isinstance(raw, dict):
        return None
    try:
        return Verification(
            bool(raw["ok"]), datetime.fromisoformat(raw["checked_at"]), str(raw["message"])
        )
    except KeyError, ValueError:
        return None


def run_scheduled(
    settings: Settings, on_failure: Callable[[str], None] | None = None
) -> Backup | None:
    """The daily job: back up, verify, rotate; remember the outcome."""
    now = utcnow().replace(microsecond=0).isoformat()
    try:
        backup = create(settings, "auto")
        result = verify(settings, backup.name)
        if not result.ok:
            raise BackupError(f"verification failed: {result.message}")
        rotate(settings)
    except BackupBusy:
        return None
    except Exception as e:
        message = str(e) or type(e).__name__
        log.error("automatic backup failed", extra={"error": message})
        _record(settings, lambda s: s.update(last_attempt=now, last_error=message))
        if on_failure:
            on_failure(message)
        return None
    _record(
        settings,
        lambda s: s.update(
            last_attempt=now, last_success=now, last_backup=backup.name, last_error=None
        ),
    )
    return backup


# --- schedule ------------------------------------------------------------------------


def zone(settings: Settings) -> ZoneInfo:
    return ZoneInfo(settings.timezone)


def next_at(settings: Settings, hhmm: str, after: datetime) -> datetime:
    """The next time ``hhmm`` (local time in ``settings.timezone``), in UTC,
    strictly after ``after``."""
    tz = zone(settings)
    hour, minute = (int(x) for x in hhmm.split(":"))
    local = after.astimezone(tz)
    candidate = datetime.combine(local.date(), time(hour, minute), tz)
    if candidate <= local:
        candidate = datetime.combine(local.date() + timedelta(days=1), time(hour, minute), tz)
    return candidate.astimezone(UTC)


def next_run(settings: Settings, after: datetime) -> datetime:
    """The next scheduled backup (in UTC) strictly after ``after``."""
    return next_at(settings, settings.backup_time, after)


def missed(settings: Settings, now: datetime) -> bool:
    """True when the last scheduled run should have happened but no automatic
    backup succeeded since (the server was off at that time, or it failed)."""
    last = read_status(settings).get("last_success")
    previous = next_run(settings, now - timedelta(days=1))
    if previous > now:
        return False
    if not last:
        return True
    try:
        return datetime.fromisoformat(last) < previous
    except ValueError:
        return True


async def scheduler(
    settings: Settings,
    on_failure: Callable[[str], None] | None = None,
    catch_up_delay: float = 300,
) -> None:
    """Runs forever: a missed backup shortly after start, then one every day."""
    if missed(settings, utcnow()):
        await asyncio.sleep(catch_up_delay)
        await asyncio.to_thread(run_scheduled, settings, on_failure)
    while True:
        wait = (next_run(settings, utcnow()) - utcnow()).total_seconds()
        await asyncio.sleep(max(wait, 1))
        await asyncio.to_thread(run_scheduled, settings, on_failure)
