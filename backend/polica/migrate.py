"""Run database migrations on start-up, backing up the database first."""

import logging
import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from polica.config import Settings
from polica.db import make_engine, utcnow

log = logging.getLogger(__name__)
ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"


def alembic_config(url: str) -> Config:
    cfg = Config(str(ALEMBIC_INI))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def revisions(url: str) -> tuple[str | None, str | None]:
    """Return ``(current, head)`` revisions."""
    cfg = alembic_config(url)
    head = ScriptDirectory.from_config(cfg).get_current_head()
    engine = make_engine(url)
    try:
        with engine.connect() as conn:
            current = MigrationContext.configure(conn).get_current_revision()
    finally:
        engine.dispose()
    return current, head


def backup_database(settings: Settings, reason: str) -> Path | None:
    src = settings.database_path
    if not src.exists():
        return None
    settings.backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = utcnow().strftime("%Y%m%dT%H%M%SZ")
    dest = settings.backup_dir / f"polica-{reason}-{stamp}.db"
    with sqlite3.connect(src) as source, sqlite3.connect(dest) as target:
        source.backup(target)
    return dest


def upgrade(settings: Settings) -> None:
    url = settings.database_url
    current, head = revisions(url)
    if current == head:
        return
    if current is not None:  # an existing database: keep a copy before changing it
        backup = backup_database(settings, "pre-migration")
        if backup:
            log.info("database backed up before migration", extra={"backup": backup.name})
    cfg = alembic_config(url)
    engine = make_engine(url)
    try:
        with engine.begin() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, "head")
    finally:
        engine.dispose()
    log.info("database migrated")
