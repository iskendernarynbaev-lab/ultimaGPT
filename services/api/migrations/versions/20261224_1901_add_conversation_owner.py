"""add conversation owner

Revision ID: 4f50f2812dfb
Revises: eac02832ee2a
Create Date: 2026-12-24 19:01:33.954594+00:00
"""

import sqlalchemy as sa
from alembic import op

revision: str = "4f50f2812dfb"
down_revision: str | None = "eac02832ee2a"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    # Владельца старых диалогов определить нельзя: если они есть, миграция упадёт,
    # а не удалит их и не припишет кому попало.
    op.add_column(
        "conversations",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        schema="ultima_db",
    )
    op.drop_index(
        op.f("ix_conversations_created_at_id"),
        table_name="conversations",
        schema="ultima_db",
    )
    op.create_index(
        op.f("ix_conversations_user_id_created_at_id"),
        "conversations",
        ["user_id", "created_at", "id"],
        unique=False,
        schema="ultima_db",
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_conversations_user_id_created_at_id"),
        table_name="conversations",
        schema="ultima_db",
    )
    op.create_index(
        op.f("ix_conversations_created_at_id"),
        "conversations",
        ["created_at", "id"],
        unique=False,
        schema="ultima_db",
    )
    op.drop_column("conversations", "user_id", schema="ultima_db")
