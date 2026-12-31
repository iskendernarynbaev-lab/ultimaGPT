from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, Index, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from ultima_api.db.base import Base

AGENT_NAME_MAX_LENGTH = 40
AGENT_MODEL_MAX_LENGTH = 50


class Agent(Base):
    """Настройки, с которыми harness отвечает в диалогах этого агента."""

    __tablename__ = "agents"
    __table_args__ = (Index(None, "user_id", "created_at", "id"),)

    id: Mapped[UUID] = mapped_column(
        primary_key=True, server_default=func.gen_random_uuid()
    )
    # Без внешнего ключа: пользователи принадлежат сервису auth.
    user_id: Mapped[UUID]
    name: Mapped[str] = mapped_column(String(AGENT_NAME_MAX_LENGTH))
    # Название из палитры web, а не код цвета: оттенок можно менять без миграции.
    color: Mapped[str] = mapped_column(String(20))
    instructions: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(String(AGENT_MODEL_MAX_LENGTH))
    search_documents: Mapped[bool]
    # Доступ к файлам проекта: none, read или write. Проверяет и применяет его harness.
    files: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
