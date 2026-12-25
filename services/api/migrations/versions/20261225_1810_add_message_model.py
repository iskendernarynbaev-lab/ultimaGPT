"""add message model

Revision ID: c47e90b1d25f
Revises: 9b27d1c4e8a3
Create Date: 2026-12-25 18:10:00.000000+00:00
"""

import sqlalchemy as sa
from alembic import op

revision: str = "c47e90b1d25f"
down_revision: str | None = "9b27d1c4e8a3"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "messages",
        sa.Column("model", sa.String(length=50), nullable=True),
        schema="ultima_db",
    )


def downgrade() -> None:
    op.drop_column("messages", "model", schema="ultima_db")
