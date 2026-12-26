"""add attachments

Revision ID: e2d8a4b7013c
Revises: c47e90b1d25f
Create Date: 2026-12-26 12:00:00.000000+00:00
"""

import sqlalchemy as sa
from alembic import op

revision: str = "e2d8a4b7013c"
down_revision: str | None = "c47e90b1d25f"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "attachments",
        sa.Column(
            "id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("message_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.SmallInteger(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["message_id"],
            ["ultima_db.messages.id"],
            name=op.f("fk_attachments_message_id_messages"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_attachments")),
        schema="ultima_db",
    )
    op.create_index(
        op.f("ix_attachments_message_id_position"),
        "attachments",
        ["message_id", "position"],
        unique=True,
        schema="ultima_db",
    )


def downgrade() -> None:
    # Индекс и ограничения удаляются вместе с таблицей.
    op.drop_table("attachments", schema="ultima_db")
