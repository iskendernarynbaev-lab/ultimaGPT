"""add agent file access

Revision ID: d7f1b3c86e42
Revises: c4e7a2d95b18
Create Date: 2026-12-31 21:00:00.000000+00:00
"""

import sqlalchemy as sa
from alembic import op

revision: str = "d7f1b3c86e42"
down_revision: str | None = "c4e7a2d95b18"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # Созданные раньше агенты доступа к файлам не получают.
    op.add_column(
        "agents",
        sa.Column("files", sa.String(length=10), server_default="none", nullable=False),
        schema="ultima_db",
    )
    op.alter_column("agents", "files", server_default=None, schema="ultima_db")


def downgrade() -> None:
    op.drop_column("agents", "files", schema="ultima_db")
