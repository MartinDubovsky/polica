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


def _insert(c: sqlite3.Connection, table: str, **values: object) -> None:
    """Insert a row, filling the other required columns with plain values."""
    for _, name, typ, notnull, default, pk in c.execute(f"PRAGMA table_info({table})"):
        if name in values or not notnull or default is not None or pk:
            continue
        t = typ.upper()
        values[name] = (
            0
            if any(k in t for k in ("INT", "BOOL", "FLOAT", "NUMERIC"))
            else "{}"
            if t == "JSON"
            else NOW
            if "DATE" in t
            else "x"
        )
    cols = ", ".join(values)
    marks = ", ".join("?" for _ in values)
    c.execute(f"INSERT INTO {table} ({cols}) VALUES ({marks})", tuple(values.values()))  # noqa: S608


def test_edition_columns_down_keep_items(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    migrate.upgrade(s)
    lib, work, edition, item = (uuid.uuid4().hex for _ in range(4))
    c = sqlite3.connect(s.database_path)
    _insert(c, "libraries", id=lib, name="Knižnica")
    _insert(c, "works", id=work, library_id=lib, title="Kniha", title_key="kniha", version=1)
    _insert(
        c, "editions", id=edition, library_id=lib, format="print_book", version=1,
        community_rating=4.5, community_rating_count=12, toc_text="1. Úvod",
    )  # fmt: skip
    _insert(c, "edition_works", edition_id=edition, work_id=work, position=0)
    _insert(c, "items", id=item, library_id=lib, edition_id=edition, kind="physical", version=1)
    c.commit()
    c.close()

    migrate.downgrade(s, "6f3e50e2143c")  # rebuilds the editions table
    c = sqlite3.connect(s.database_path)
    assert c.execute("SELECT count(*) FROM items").fetchone()[0] == 1
    assert c.execute("SELECT count(*) FROM edition_works").fetchone()[0] == 1
    c.close()
    migrate.upgrade(s)
    c = sqlite3.connect(s.database_path)
    assert c.execute("SELECT community_rating FROM editions").fetchone()[0] is None
    c.close()


def test_note_anchors_down_keep_notes(tmp_path: Path) -> None:
    s = _settings(tmp_path)
    migrate.upgrade(s)
    lib, work, note = (uuid.uuid4().hex for _ in range(3))
    c = sqlite3.connect(s.database_path)
    _insert(c, "libraries", id=lib, name="Knižnica")
    _insert(c, "works", id=work, library_id=lib, title="Kniha", title_key="kniha", version=1)
    _insert(
        c, "notes", id=note, library_id=lib, work_id=work, text="Veta", version=1,
        comment="Moje", anchor='{"locator": "x"}',
    )  # fmt: skip
    c.commit()
    c.close()
    migrate.downgrade(s, "ec43ec17c230")
    c = sqlite3.connect(s.database_path)
    assert c.execute("SELECT text FROM notes").fetchall() == [("Veta",)]
    c.close()
    migrate.upgrade(s)
    c = sqlite3.connect(s.database_path)
    assert c.execute("SELECT text, anchor FROM notes").fetchall() == [("Veta", None)]
    c.close()
