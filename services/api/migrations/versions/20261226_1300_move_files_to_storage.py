"""move files to storage

Revision ID: 7f3c5e91a2d6
Revises: e2d8a4b7013c
Create Date: 2026-12-26 13:00:00.000000+00:00
"""

import sqlalchemy as sa
from alembic import op

revision: str = "7f3c5e91a2d6"
down_revision: str | None = "e2d8a4b7013c"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # Миграция не умеет писать в S3, а терять содержимое молча нельзя.
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT FROM ultima_db.attachments) THEN
                RAISE EXCEPTION 'Expected no attachments: move their content '
                    'to S3 as attachments/<id> or delete the rows first';
            END IF;
        END $$
    """)
    op.drop_column("attachments", "content", schema="ultima_db")
    op.alter_column("attachments", "id", server_default=None, schema="ultima_db")


def downgrade() -> None:
    op.alter_column(
        "attachments",
        "id",
        server_default=sa.text("gen_random_uuid()"),
        schema="ultima_db",
    )
    # У существующих файлов содержимое станет пустым: оно остаётся в S3.
    op.add_column(
        "attachments",
        sa.Column("content", sa.Text(), server_default="", nullable=False),
        schema="ultima_db",
    )
    op.alter_column("attachments", "content", server_default=None, schema="ultima_db")
