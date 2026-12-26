"""add file deletion

Revision ID: b81d4f6a09e3
Revises: 7f3c5e91a2d6
Create Date: 2026-12-26 18:00:00.000000+00:00
"""

import sqlalchemy as sa
from alembic import op

revision: str = "b81d4f6a09e3"
down_revision: str | None = "7f3c5e91a2d6"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "attachments",
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        schema="ultima_db",
    )
    op.create_table(
        "file_deletions",
        sa.Column("file_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("file_id", name=op.f("pk_file_deletions")),
        schema="ultima_db",
    )


def downgrade() -> None:
    op.drop_table("file_deletions", schema="ultima_db")
    # Без отметки эти файлы выглядели бы доступными, а содержимого у них нет.
    op.execute("DELETE FROM ultima_db.attachments WHERE deleted_at IS NOT NULL")
    op.drop_column("attachments", "deleted_at", schema="ultima_db")
