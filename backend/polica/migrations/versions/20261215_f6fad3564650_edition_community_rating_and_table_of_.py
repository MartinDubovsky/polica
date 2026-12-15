"""edition community rating and table of contents

Revision ID: f6fad3564650
Revises: 6f3e50e2143c
Create Date: 2026-12-15 14:35:29.968446
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f6fad3564650"
down_revision: str | None = "6f3e50e2143c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _columns() -> list[sa.Column[object]]:
    return [
        sa.Column("community_rating", sa.Float(), nullable=True),
        sa.Column("community_rating_count", sa.Integer(), nullable=True),
        sa.Column("community_rating_source", sa.String(length=50), nullable=True),
        sa.Column("toc_text", sa.Text(), nullable=True),
        sa.Column("toc_url", sa.String(length=1000), nullable=True),
    ]


# The full-text index gets a column for tables of contents. It is filled again on
# the next start, when polica.search.ensure_index finds it empty.
FTS_COLUMNS = "work_id UNINDEXED, library_id UNINDEXED, title, people, series, subjects, extra"


def _fts(columns: str) -> None:
    op.execute("DROP TABLE IF EXISTS works_fts")
    op.execute(f"CREATE VIRTUAL TABLE works_fts USING fts5({columns}, tokenize = 'unicode61')")


def upgrade() -> None:
    # Plain ADD COLUMN: batch mode would rebuild the editions table.
    for column in _columns():
        op.add_column("editions", column)
    _fts(FTS_COLUMNS + ", contents")
    op.execute(
        "INSERT INTO works_fts (works_fts, rank) VALUES ('rank', 'bm25(1, 1, 1, 1, 1, 1, 1, 0.2)')"
    )


def downgrade() -> None:
    _fts(FTS_COLUMNS)
    with op.batch_alter_table("editions", schema=None) as batch_op:
        for column in reversed(_columns()):
            batch_op.drop_column(column.name)
