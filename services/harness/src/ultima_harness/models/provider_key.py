from datetime import datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import DateTime, Enum, LargeBinary, String, func
from sqlalchemy.orm import Mapped, mapped_column

from ultima_harness.db.base import Base


class KeyProvider(StrEnum):
    """Провайдеры, к которым пользователь подключает свой ключ."""

    ANTHROPIC = "anthropic"


def _enum_values(enum: type[KeyProvider]) -> list[str]:
    return [member.value for member in enum]


class ProviderKey(Base):
    """Ключ пользователя. Один на провайдера, поэтому они и есть первичный ключ."""

    __tablename__ = "provider_keys"

    # Без внешнего ключа: пользователи принадлежат сервису auth.
    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    provider: Mapped[KeyProvider] = mapped_column(
        Enum(
            KeyProvider,
            name="provider",
            native_enum=False,
            create_constraint=True,
            length=20,
            values_callable=_enum_values,
        ),
        primary_key=True,
    )
    encrypted_key: Mapped[bytes] = mapped_column(LargeBinary)
    # Открытым текстом: по нему пользователь узнаёт свой ключ.
    last_four: Mapped[str] = mapped_column(String(4))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
