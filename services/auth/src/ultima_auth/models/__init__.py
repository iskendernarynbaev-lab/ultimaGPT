"""Импорт моделей регистрирует таблицы в Base.metadata, его читает Alembic."""

from ultima_auth.models.refresh_token import RefreshToken
from ultima_auth.models.user import Role, User

__all__ = ["RefreshToken", "Role", "User"]
