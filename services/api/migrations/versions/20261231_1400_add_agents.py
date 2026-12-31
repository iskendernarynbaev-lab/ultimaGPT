"""add agents

Revision ID: c4e7a2d95b18
Revises: b81d4f6a09e3
Create Date: 2026-12-31 14:00:00.000000+00:00
"""

import sqlalchemy as sa
from alembic import op

revision: str = "c4e7a2d95b18"
down_revision: str | None = "b81d4f6a09e3"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "agents",
        sa.Column(
            "id",
            sa.Uuid(),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.Column("color", sa.String(length=20), nullable=False),
        sa.Column("instructions", sa.Text(), nullable=False),
        sa.Column("model", sa.String(length=50), nullable=False),
        sa.Column("search_documents", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agents")),
        schema="ultima_db",
    )
    op.create_index(
        op.f("ix_agents_user_id_created_at_id"),
        "agents",
        ["user_id", "created_at", "id"],
        schema="ultima_db",
    )
    op.add_column(
        "conversations",
        sa.Column("agent_id", sa.Uuid(), nullable=True),
        schema="ultima_db",
    )
    op.create_index(
        op.f("ix_conversations_agent_id"),
        "conversations",
        ["agent_id"],
        schema="ultima_db",
    )
    op.create_foreign_key(
        op.f("fk_conversations_agent_id_agents"),
        "conversations",
        "agents",
        ["agent_id"],
        ["id"],
        source_schema="ultima_db",
        referent_schema="ultima_db",
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_column("conversations", "agent_id", schema="ultima_db")
    op.drop_table("agents", schema="ultima_db")
