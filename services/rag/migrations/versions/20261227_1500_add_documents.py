"""add documents, chunks and sync queue

Revision ID: 8a41f0c6be27
Revises: 3c9e51d7a0f4
Create Date: 2026-12-27 15:00:00.000000+00:00
"""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import VECTOR
from sqlalchemy.dialects import postgresql

revision: str = "8a41f0c6be27"
down_revision: str | None = "3c9e51d7a0f4"
branch_labels: str | None = None
depends_on: str | None = None

SCHEMA = "ultima_rag"
NOW = sa.text("now()")


def upgrade() -> None:
    # Нужен установленный на сервере pgvector, см. README.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # now(): уже выбранные разделы загрузятся сразу.
    op.add_column(
        "confluence_spaces",
        sa.Column(
            "next_sync_at",
            sa.DateTime(timezone=True),
            server_default=NOW,
            nullable=False,
        ),
        schema=SCHEMA,
    )
    for name in ("syncing_until", "synced_at"):
        op.add_column(
            "confluence_spaces",
            sa.Column(name, sa.DateTime(timezone=True), nullable=True),
            schema=SCHEMA,
        )
    op.add_column(
        "confluence_spaces",
        sa.Column("sync_error", sa.String(length=50), nullable=True),
        schema=SCHEMA,
    )
    op.create_index(
        op.f("ix_confluence_spaces_next_sync_at"),
        "confluence_spaces",
        ["next_sync_at"],
        schema=SCHEMA,
    )

    op.create_table(
        "documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.String(length=100), nullable=False),
        sa.Column("space_id", sa.String(length=100), nullable=False),
        sa.Column("page_id", sa.String(length=100), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("index_version", sa.String(length=100), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=NOW,
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "site_id", "space_id"],
            [
                f"{SCHEMA}.confluence_spaces.user_id",
                f"{SCHEMA}.confluence_spaces.site_id",
                f"{SCHEMA}.confluence_spaces.space_id",
            ],
            name=op.f("fk_documents_user_id_site_id_space_id_confluence_spaces"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_documents")),
        sa.UniqueConstraint(
            "user_id",
            "site_id",
            "space_id",
            "page_id",
            name=op.f("uq_documents_user_id_site_id_space_id_page_id"),
        ),
        schema=SCHEMA,
    )
    op.create_table(
        "chunks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("context", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("embedding", VECTOR(1024), nullable=False),
        sa.Column(
            "search",
            postgresql.TSVECTOR(),
            sa.Computed(
                "to_tsvector('russian'::regconfig, context || ' ' || content)",
                persisted=True,
            ),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            [f"{SCHEMA}.documents.id"],
            name=op.f("fk_chunks_document_id_documents"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_chunks")),
        schema=SCHEMA,
    )
    op.create_index(
        op.f("ix_chunks_document_id"), "chunks", ["document_id"], schema=SCHEMA
    )
    op.create_index(
        op.f("ix_chunks_search"),
        "chunks",
        ["search"],
        schema=SCHEMA,
        postgresql_using="gin",
    )


def downgrade() -> None:
    # Расширение vector не удаляем: им могут пользоваться другие схемы базы.
    op.drop_table("chunks", schema=SCHEMA)
    op.drop_table("documents", schema=SCHEMA)
    op.drop_index(
        op.f("ix_confluence_spaces_next_sync_at"),
        table_name="confluence_spaces",
        schema=SCHEMA,
    )
    for name in ("sync_error", "synced_at", "syncing_until", "next_sync_at"):
        op.drop_column("confluence_spaces", name, schema=SCHEMA)
