from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column, query_expression

from ultima_api.db.base import Base
from ultima_api.models.agent import Agent

TITLE_MAX_LENGTH = 200


class Conversation(Base):
    __tablename__ = "conversations"
    # Для списка диалогов пользователя «сначала новые»; id делает порядок однозначным.
    __table_args__ = (Index(None, "user_id", "created_at", "id"),)

    id: Mapped[UUID] = mapped_column(
        primary_key=True, server_default=func.gen_random_uuid()
    )
    # Без внешнего ключа: пользователи принадлежат сервису auth.
    user_id: Mapped[UUID]
    title: Mapped[str] = mapped_column(String(TITLE_MAX_LENGTH))
    # Пусто у обычных диалогов и после удаления агента.
    agent_id: Mapped[UUID | None] = mapped_column(
        ForeignKey(Agent.id, ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    # Не колонка: заполняется только в списке диалогов.
    file_count: Mapped[int | None] = query_expression()
