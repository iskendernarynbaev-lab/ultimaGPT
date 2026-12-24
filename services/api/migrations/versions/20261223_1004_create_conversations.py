"""create conversations

Revision ID: eac02832ee2a
Revises: base
Create Date: 2026-12-23 10:04:07.183474+00:00
"""

import sqlalchemy as sa
from alembic import op

revision: str = "eac02832ee2a"
down_revision: str | None = None
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "conversations",
        sa.Column(
            "id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversations")),
        schema="ultima_db",
    )
    op.create_index(
        op.f("ix_conversations_created_at_id"),
        "conversations",
        ["created_at", "id"],
        schema="ultima_db",
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_conversations_created_at_id"),
        table_name="conversations",
        schema="ultima_db",
    )
    op.drop_table("conversations", schema="ultima_db")
