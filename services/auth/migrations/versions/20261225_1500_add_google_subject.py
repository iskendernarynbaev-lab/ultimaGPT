"""add google subject

Revision ID: 3c8e51d7a902
Revises: f6410ebc3766
Create Date: 2026-12-25 15:00:00+00:00
"""

import secrets

import sqlalchemy as sa
from alembic import op
from argon2 import PasswordHasher

revision: str = "3c8e51d7a902"
down_revision: str | None = "f6410ebc3766"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("google_subject", sa.String(length=255), nullable=True),
        schema="ultima_auth",
    )
    op.create_unique_constraint(
        op.f("uq_users_google_subject"),
        "users",
        ["google_subject"],
        schema="ultima_auth",
    )
    op.alter_column("users", "password_hash", nullable=True, schema="ultima_auth")


def downgrade() -> None:
    # Прежняя схема требует пароль. Пользователей Google не удаляем, а ставим
    # случайный пароль, который никто не знает: новый задаст администратор.
    unknown_password = PasswordHasher().hash(secrets.token_urlsafe(32))
    op.execute(
        sa.text(
            "UPDATE ultima_auth.users SET password_hash = :hash"
            " WHERE password_hash IS NULL"
        ).bindparams(hash=unknown_password)
    )
    op.alter_column("users", "password_hash", nullable=False, schema="ultima_auth")
    op.drop_constraint(
        op.f("uq_users_google_subject"), "users", schema="ultima_auth", type_="unique"
    )
    op.drop_column("users", "google_subject", schema="ultima_auth")
