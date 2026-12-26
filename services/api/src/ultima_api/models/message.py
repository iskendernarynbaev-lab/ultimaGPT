from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    DateTime,
    Enum,
    ForeignKey,
    Identity,
    Index,
    SmallInteger,
    String,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ultima_api.db.base import Base
from ultima_api.models.conversation import Conversation

MODEL_MAX_LENGTH = 50
FILE_NAME_MAX_LENGTH = 255


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"


class MessageStatus(StrEnum):
    RUNNING = "running"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    FAILED = "failed"


def _enum_values(enum: type[StrEnum]) -> list[str]:
    return [member.value for member in enum]


def _check_enum(enum: type[StrEnum], name: str) -> Enum:
    """Строка с CHECK вместо типа ENUM: набор значений проще менять миграцией."""
    return Enum(
        enum,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=_enum_values,
    )


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        Index(None, "conversation_id", "position"),
        # Второй одновременный ответ перемешал бы историю диалога.
        Index(
            "uq_messages_running_reply",
            "conversation_id",
            unique=True,
            postgresql_where=text("status = 'running'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        primary_key=True, server_default=func.gen_random_uuid()
    )
    conversation_id: Mapped[UUID] = mapped_column(
        ForeignKey(Conversation.id, ondelete="CASCADE")
    )
    # Порядок по времени неоднозначен: вопрос и ответ создаются одной транзакцией.
    position: Mapped[int] = mapped_column(BigInteger, Identity(always=True))
    role: Mapped[MessageRole] = mapped_column(_check_enum(MessageRole, "role"))
    status: Mapped[MessageStatus] = mapped_column(_check_enum(MessageStatus, "status"))
    content: Mapped[str] = mapped_column(Text)
    # Кто ответил. Пусто у вопросов и у ответов, сохранённых до выбора моделей.
    model: Mapped[str | None] = mapped_column(String(MODEL_MAX_LENGTH))
    # lazy="raise": файлы запрашивает репозиторий, а не случайное обращение к полю.
    attachments: Mapped[list["Attachment"]] = relationship(
        order_by="Attachment.position", lazy="raise"
    )
    # Вызовы инструментов с результатами, в порядке запуска.
    tool_calls: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb")
    )
    stop_reason: Mapped[str | None] = mapped_column(String(50))
    # Пусто, если запуск не дошёл до конца: тогда расход неизвестен.
    input_tokens: Mapped[int | None]
    output_tokens: Mapped[int | None]
    cache_read_tokens: Mapped[int | None]
    cache_write_tokens: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Attachment(Base):
    """Описание файла, приложенного к вопросу. Содержимое – в FileStorage под этим id."""

    __tablename__ = "attachments"
    __table_args__ = (Index(None, "message_id", "position", unique=True),)

    # Без значения по умолчанию: файл сохраняют под этим id раньше, чем строку.
    id: Mapped[UUID] = mapped_column(primary_key=True)
    message_id: Mapped[UUID] = mapped_column(ForeignKey(Message.id, ondelete="CASCADE"))
    position: Mapped[int] = mapped_column(SmallInteger)
    name: Mapped[str] = mapped_column(String(FILE_NAME_MAX_LENGTH))
    # В байтах, чтобы показывать размер, не обращаясь к хранилищу.
    size: Mapped[int]
    # Содержимое удалено, а описание осталось: по нему понятно, о чём был вопрос.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def deleted(self) -> bool:
        return self.deleted_at is not None
