"""Alembic environment. The database URL comes from Polica settings unless the
caller passes a connection (see ``polica.migrate``)."""

from typing import Any, Literal

from alembic import context
from alembic.autogenerate.api import AutogenContext

from polica import models  # noqa: F401  (registers tables)
from polica.config import get_settings
from polica.db import Base, UTCDateTime, make_engine

config = context.config
target_metadata = Base.metadata


def run() -> None:
    connection = config.attributes.get("connection")
    if connection is not None:
        _run_with(connection)
        return
    # The alembic command line: foreign keys off as in polica.migrate.run_safely,
    # or rebuilding a table would cascade-delete rows that reference it.
    engine = make_engine(get_settings().database_url)
    with engine.connect() as conn:
        conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        conn.commit()
        _run_with(conn)
        conn.exec_driver_sql("PRAGMA foreign_keys=ON")
        conn.commit()
    engine.dispose()


def _render_item(type_: str, obj: Any, autogen_context: AutogenContext) -> str | Literal[False]:
    # Migrations must not depend on application types: store UTC datetimes as DATETIME.
    if type_ == "type" and isinstance(obj, UTCDateTime):
        return "sa.DateTime()"
    return False


def _include_object(
    obj: Any, name: str | None, type_: str, reflected: bool, compare_to: Any
) -> bool:
    # The FTS5 index and its shadow tables are managed by polica.search, not the models.
    return not (type_ == "table" and name is not None and name.startswith("works_fts"))


def _run_with(connection: object) -> None:
    context.configure(
        connection=connection,  # type: ignore[arg-type]
        target_metadata=target_metadata,
        render_as_batch=True,  # SQLite needs batch mode for ALTER TABLE
        compare_type=True,
        render_item=_render_item,
        include_object=_include_object,
    )
    with context.begin_transaction():
        context.run_migrations()


run()
