"""Migrations keep existing data, up and down.

SQLite rebuilds a table to alter it; with foreign keys on, dropping the old
table would cascade-delete the rows that reference it. These tests put data
into a database at an older revision and check it survives.
"""

import sqlite3
import uuid
from pathlib import Path

from alembic import command

from polica import migrate
from polica.config import Settings
from tests.conftest import make_settings

BEFORE_NOTIFICATIONS = "f2b537171785"
NOW = "2026-12-14 10:00:00"


def _seed(db: Path) -> None:
    user, lib = uuid.uuid4().hex, uuid.uuid4().hex
    with sqlite3.connect(db) as c:
        c.execute(
            "INSERT INTO users (id, email, display_name, password_hash, is_instance_admin,"
            " is_disabled, locale, theme, timezone, created_at, updated_at)"
            " VALUES (?, 'eva@example.org', 'Eva', 'x', 1, 0, 'sk', 'system',"
            " 'Europe/Bratislava', ?, ?)",
            (user, NOW, NOW),
        )
        c.execute(
            "INSERT INTO libraries (id, name, timezone, created_at, updated_at)"
            " VALUES (?, 'Knižnica', 'Europe/Bratislava', ?, ?)",
            (lib, NOW, NOW),
        )
        c.execute(
            "INSERT INTO memberships (id, library_id, user_id, role, created_at, updated_at)"
            " VALUES (?, ?, ?, 'owner', ?, ?)",
            (uuid.uuid4().hex, lib, user, NOW, NOW),
        )
        c.execute(
            "INSERT INTO user_sessions (id, user_id, token_hash, csrf_token, created_at,"
            " last_seen_at, expires_at) VALUES (?, ?, 'hash', 'csrf', ?, ?, ?)",
            (uuid.uuid4().hex, user, NOW, NOW, NOW),
        )
    c.close()


def _counts(db: Path) -> tuple[int, int, int]:
    c = sqlite3.connect(db)
    try:
        return (
            c.execute("SELECT count(*) FROM users").fetchone()[0],
            c.execute("SELECT count(*) FROM memberships").fetchone()[0],
            c.execute("SELECT count(*) FROM user_sessions").fetchone()[0],
        )
    finally:
        c.close()


def _settings(tmp_path: Path) -> Settings:
    s = make_settings(tmp_path)
    s.ensure_dirs()
    return s


def test_upgrade_and_downgrade_keep_rows(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    migrate.run_safely(s.database_url, lambda cfg: command.upgrade(cfg, BEFORE_NOTIFICATIONS))
    _seed(s.database_path)

    migrate.upgrade(s)
    assert _counts(s.database_path) == (1, 1, 1)
    c = sqlite3.connect(s.database_path)
    assert c.execute("SELECT email_notifications FROM users").fetchone()[0] == 1
    c.close()
    # the database was backed up before it changed
    assert any(p.name.startswith("polica-pre-migration-") for p in s.backup_dir.iterdir())

    # going down rebuilds the users table: nothing that references it may vanish
    migrate.downgrade(s, BEFORE_NOTIFICATIONS)
    assert _counts(s.database_path) == (1, 1, 1)
    migrate.upgrade(s)
    assert _counts(s.database_path) == (1, 1, 1)


def test_foreign_keys_are_on_again_after_migrating(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    migrate.upgrade(s)
    from polica.db import make_engine

    engine = make_engine(s.database_url)
    with engine.connect() as conn:
        assert conn.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
    engine.dispose()
