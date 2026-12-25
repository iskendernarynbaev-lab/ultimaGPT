"""Импорт моделей регистрирует таблицы в Base.metadata, его читает Alembic."""

from ultima_harness.models.provider_key import KeyProvider, ProviderKey

__all__ = ["KeyProvider", "ProviderKey"]
