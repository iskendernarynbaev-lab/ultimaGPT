from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import DateTime, Enum, Index, String, func, true
from sqlalchemy.orm import Mapped, mapped_column

from ultima_auth.db.base import Base

EMAIL_MAX_LENGTH = 254


class Role(StrEnum):
    USER = "user"
    ADMIN = "admin"


def _enum_values(enum: type[Role]) -> list[str]:
    return [member.value for member in enum]


class User(Base):
    __tablename__ = "users"
    # Для списка «сначала новые»; id делает порядок однозначным.
    __table_args__ = (Index(None, "created_at", "id"),)

    id: Mapped[UUID] = mapped_column(
        primary_key=True, server_default=func.gen_random_uuid()
    )
    # Всегда в нижнем регистре: приводит к нему схема запроса.
    email: Mapped[str] = mapped_column(String(EMAIL_MAX_LENGTH), unique=True)
    # Нет у тех, кто входит только через Google.
    password_hash: Mapped[str | None] = mapped_column(String(255))
    google_subject: Mapped[str | None] = mapped_column(String(255), unique=True)
    # Строка с CHECK вместо типа ENUM: набор ролей проще менять миграцией.
    role: Mapped[Role] = mapped_column(
        Enum(
            Role,
            name="role",
            native_enum=False,
            create_constraint=True,
            length=20,
            values_callable=_enum_values,
        )
    )
    is_active: Mapped[bool] = mapped_column(server_default=true())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    # Возвращать updated_at сразу из UPDATE: в async нельзя дочитать его позже.
    __mapper_args__ = {"eager_defaults": True}  # noqa: RUF012 - формат SQLAlchemy
