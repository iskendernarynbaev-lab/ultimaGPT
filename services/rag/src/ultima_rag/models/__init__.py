"""Импорт моделей регистрирует таблицы в Base.metadata, его читает Alembic."""

from ultima_rag.models.confluence import ConfluenceConnection, ConfluenceSpace
from ultima_rag.models.document import Chunk, Document

__all__ = ["Chunk", "ConfluenceConnection", "ConfluenceSpace", "Document"]
