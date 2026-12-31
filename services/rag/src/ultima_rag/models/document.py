from datetime import datetime
from uuid import UUID, uuid4

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import (
    Computed,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from ultima_rag.db.base import Base
from ultima_rag.models.confluence import ConfluenceSpace

# Размер вектора bge-m3. Другой размер потребует миграции.
EMBEDDING_SIZE = 1024


class Document(Base):
    """Страница Confluence, доступная поиску.

    У каждого пользователя своя копия: права в Confluence у всех разные,
    а поиск не должен показать страницу тому, кто её не видит.
    """

    __tablename__ = "documents"
    __table_args__ = (
        # Раздел убрали из выбранных – его страницы исчезают вместе с ним.
        ForeignKeyConstraint(
            ["user_id", "site_id", "space_id"],
            [
                ConfluenceSpace.user_id,
                ConfluenceSpace.site_id,
                ConfluenceSpace.space_id,
            ],
            ondelete="CASCADE",
        ),
        UniqueConstraint("user_id", "site_id", "space_id", "page_id"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID]
    site_id: Mapped[str] = mapped_column(String(100))
    space_id: Mapped[str] = mapped_column(String(100))
    page_id: Mapped[str] = mapped_column(String(100))
    # Версия страницы в Confluence: не изменилась – обрабатывать незачем.
    version: Mapped[int]
    # Чем обработана: модель эмбеддингов и правила нарезки.
    index_version: Mapped[str] = mapped_column(String(100))
    title: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Chunk(Base):
    """Кусок страницы: его находит поиск и читает модель."""

    __tablename__ = "chunks"
    # Индекса по векторам нет намеренно: поиск всегда внутри страниц одного
    # пользователя, и точный перебор по ним быстрее и полнее приближённого.
    __table_args__ = (Index(None, "search", postgresql_using="gin"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    document_id: Mapped[UUID] = mapped_column(
        ForeignKey(Document.id, ondelete="CASCADE"), index=True
    )
    position: Mapped[int]
    # Название страницы и заголовки над куском.
    context: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(VECTOR(EMBEDDING_SIZE))
    # Конфигурация russian разбирает и английские слова.
    search: Mapped[str] = mapped_column(
        TSVECTOR,
        Computed(
            "to_tsvector('russian'::regconfig, context || ' ' || content)",
            persisted=True,
        ),
    )
