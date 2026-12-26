"""create confluence connections and spaces

Revision ID: 3c9e51d7a0f4
Revises: base
Create Date: 2026-12-27 09:00:00.000000+00:00
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "3c9e51d7a0f4"
down_revision: str | None = None
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "confluence_connections",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("encrypted_access_token", sa.LargeBinary(), nullable=False),
        sa.Column("encrypted_refresh_token", sa.LargeBinary(), nullable=False),
        sa.Column("access_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sites", postgresql.JSONB(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_confluence_connections")),
        schema="ultima_rag",
    )
    op.create_table(
        "confluence_spaces",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.String(length=100), nullable=False),
        sa.Column("space_id", sa.String(length=100), nullable=False),
        sa.Column("key", sa.String(length=255), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["ultima_rag.confluence_connections.user_id"],
            name=op.f("fk_confluence_spaces_user_id_confluence_connections"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "user_id", "site_id", "space_id", name=op.f("pk_confluence_spaces")
        ),
        schema="ultima_rag",
    )


def downgrade() -> None:
    op.drop_table("confluence_spaces", schema="ultima_rag")
    op.drop_table("confluence_connections", schema="ultima_rag")
