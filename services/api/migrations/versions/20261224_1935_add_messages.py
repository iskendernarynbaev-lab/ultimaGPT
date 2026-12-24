"""add messages

Revision ID: 9b27d1c4e8a3
Revises: 4f50f2812dfb
Create Date: 2026-12-24 19:35:53.000000+00:00
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "9b27d1c4e8a3"
down_revision: str | None = "4f50f2812dfb"
branch_labels: str | None = None
depends_on: str | None = None

ROLE = sa.Enum(
    "user",
    "assistant",
    name="role",
    native_enum=False,
    create_constraint=True,
    length=20,
)
STATUS = sa.Enum(
    "running",
    "completed",
    "cancelled",
    "failed",
    name="status",
    native_enum=False,
    create_constraint=True,
    length=20,
)


def upgrade() -> None:
    op.create_table(
        "messages",
        sa.Column(
            "id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column(
            "position", sa.BigInteger(), sa.Identity(always=True), nullable=False
        ),
        sa.Column("role", ROLE, nullable=False),
        sa.Column("status", STATUS, nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "tool_calls",
            postgresql.JSONB(),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("stop_reason", sa.String(length=50), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("cache_read_tokens", sa.Integer(), nullable=True),
        sa.Column("cache_write_tokens", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["ultima_db.conversations.id"],
            name=op.f("fk_messages_conversation_id_conversations"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_messages")),
        schema="ultima_db",
    )
    op.create_index(
        op.f("ix_messages_conversation_id_position"),
        "messages",
        ["conversation_id", "position"],
        unique=False,
        schema="ultima_db",
    )
    op.create_index(
        "uq_messages_running_reply",
        "messages",
        ["conversation_id"],
        unique=True,
        schema="ultima_db",
        postgresql_where=sa.text("status = 'running'"),
    )


def downgrade() -> None:
    # Индексы и ограничения удаляются вместе с таблицей.
    op.drop_table("messages", schema="ultima_db")
