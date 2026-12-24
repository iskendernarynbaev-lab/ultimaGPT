"""Импорт моделей регистрирует таблицы в Base.metadata, его читает Alembic."""

from ultima_api.models.conversation import Conversation
from ultima_api.models.message import Message, MessageRole, MessageStatus

__all__ = ["Conversation", "Message", "MessageRole", "MessageStatus"]
