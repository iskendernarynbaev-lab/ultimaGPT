from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, ForeignKey, LargeBinary, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ultima_rag.db.base import Base


class ConfluenceConnection(Base):
    """Доступ к Confluence. У пользователя один, поэтому user_id – первичный ключ."""

    __tablename__ = "confluence_connections"

    # Без внешнего ключа: пользователи принадлежат сервису auth.
    user_id: Mapped[UUID] = mapped_column(primary_key=True)
    encrypted_access_token: Mapped[bytes] = mapped_column(LargeBinary)
    encrypted_refresh_token: Mapped[bytes] = mapped_column(LargeBinary)
    access_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Сайты, выбранные на странице Atlassian: id, name, url.
    sites: Mapped[list[dict[str, str]]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ConfluenceSpace(Base):
    """Раздел, который пользователь выбрал для поиска."""

    __tablename__ = "confluence_spaces"

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey(ConfluenceConnection.user_id, ondelete="CASCADE"), primary_key=True
    )
    site_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    space_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    key: Mapped[str] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(Text)
    # Очередь фоновой загрузки, см. SyncRepository.
    next_sync_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    # Раздел занят воркером до этого времени. Если воркер упал, срок просто выйдет.
    syncing_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Код последней неудачи, null – последняя загрузка удалась.
    sync_error: Mapped[str | None] = mapped_column(String(50))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
