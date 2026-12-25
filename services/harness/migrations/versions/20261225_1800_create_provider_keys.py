"""create provider keys

Revision ID: 5a1f7c20be46
Revises: base
Create Date: 2026-12-25 18:00:00.000000+00:00
"""

import sqlalchemy as sa
from alembic import op

revision: str = "5a1f7c20be46"
down_revision: str | None = None
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "provider_keys",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "provider",
            sa.Enum(
                "anthropic",
                name="provider",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column("encrypted_key", sa.LargeBinary(), nullable=False),
        sa.Column("last_four", sa.String(length=4), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("user_id", "provider", name=op.f("pk_provider_keys")),
        schema="ultima_harness",
    )


def downgrade() -> None:
    op.drop_table("provider_keys", schema="ultima_harness")
