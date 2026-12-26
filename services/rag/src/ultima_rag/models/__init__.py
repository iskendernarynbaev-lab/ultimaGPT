"""Импорт моделей регистрирует таблицы в Base.metadata, его читает Alembic."""

from ultima_rag.models.confluence import ConfluenceConnection, ConfluenceSpace

__all__ = ["ConfluenceConnection", "ConfluenceSpace"]
