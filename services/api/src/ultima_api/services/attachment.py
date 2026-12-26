import logging
from collections.abc import Sequence
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from ultima_api.exceptions import AttachmentNotFoundError
from ultima_api.models import Attachment
from ultima_api.repositories.attachment import AttachmentRepository, StoredFile
from ultima_api.services.file_cleanup import FileCleanup
from ultima_api.storage import FileStorage

logger = logging.getLogger(__name__)


class AttachmentService:
    def __init__(
        self,
        session: AsyncSession,
        attachments: AttachmentRepository,
        storage: FileStorage,
        cleanup: FileCleanup,
    ) -> None:
        self._session = session
        self._attachments = attachments
        self._storage = storage
        self._cleanup = cleanup

    async def list_recent(
        self, user_id: UUID, *, limit: int, offset: int
    ) -> Sequence[StoredFile]:
        return await self._attachments.list_recent(user_id, limit=limit, offset=offset)

    async def read(
        self, user_id: UUID, attachment_id: UUID
    ) -> tuple[Attachment, bytes]:
        attachment = await self._attachments.get(user_id, attachment_id)
        if attachment is None:
            raise AttachmentNotFoundError(attachment_id)
        # Вернуть соединение с базой: хранилище может отвечать долго.
        await self._session.commit()
        return attachment, await self._storage.read(attachment_id)

    async def delete(self, user_id: UUID, ids: Sequence[UUID] | None) -> int:
        """Удалить содержимое файлов, при ids=None всех. Сообщения остаются."""
        deleted = await self._attachments.mark_deleted(user_id, ids)
        await self._cleanup.schedule(self._session, deleted)
        await self._session.commit()
        await self._cleanup.purge(deleted)
        logger.info("%s attachments deleted", len(deleted))
        return len(deleted)
