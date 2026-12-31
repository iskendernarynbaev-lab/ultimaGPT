"""Импорт моделей регистрирует таблицы в Base.metadata, его читает Alembic."""

from ultima_api.models.agent import Agent
from ultima_api.models.conversation import Conversation
from ultima_api.models.file_deletion import FileDeletion
from ultima_api.models.message import (
    Attachment,
    Message,
    MessageRole,
    MessageStatus,
)

__all__ = [
    "Agent",
    "Attachment",
    "Conversation",
    "FileDeletion",
    "Message",
    "MessageRole",
    "MessageStatus",
]
