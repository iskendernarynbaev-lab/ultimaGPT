from datetime import datetime
from uuid import UUID

from sqlalchemy import DateTime, func
from sqlalchemy.orm import Mapped, mapped_column

from ultima_api.db.base import Base


class FileDeletion(Base):
    """Файл, который осталось удалить из хранилища.

    Строка появляется в той же транзакции, что и само удаление, поэтому сбой
    хранилища или сервиса не оставит файл навсегда.
    """

    __tablename__ = "file_deletions"

    # Без внешнего ключа: описания файла к этому моменту может уже не быть.
    file_id: Mapped[UUID] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
