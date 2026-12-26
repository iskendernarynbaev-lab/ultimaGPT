import asyncio
import logging
from collections.abc import Sequence
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ultima_api.exceptions import StorageUnavailableError
from ultima_api.repositories.file_deletion import FileDeletionRepository
from ultima_api.storage import FileStorage

logger = logging.getLogger(__name__)

RETRY_INTERVAL_SECONDS = 60
# Столько файлов S3 удаляет одним запросом.
BATCH_SIZE = 1000


class FileCleanup:
    """Удаляет файлы из хранилища и повторяет попытку, если оно не ответило.

    Порядок: schedule() в транзакции удаления, commit, затем purge(). Откат
    транзакции вернул бы описание файла, а удалённое содержимое – нет.
    """

    def __init__(
        self, session_factory: async_sessionmaker[AsyncSession], storage: FileStorage
    ) -> None:
        self._session_factory = session_factory
        self._storage = storage

    async def schedule(self, session: AsyncSession, file_ids: Sequence[UUID]) -> None:
        if file_ids:
            await FileDeletionRepository(session).add(file_ids)

    async def purge(self, file_ids: Sequence[UUID]) -> None:
        """Удалить сразу. При сбое файлы останутся в очереди."""
        if not file_ids:
            return
        try:
            await self._delete(file_ids)
        except StorageUnavailableError:
            logger.warning("%s files will be deleted later", len(file_ids))

    async def run_once(self) -> None:
        """Удалить всё, что накопилось в очереди."""
        while True:
            async with self._session_factory() as session:
                file_ids = await FileDeletionRepository(session).list_oldest(
                    limit=BATCH_SIZE
                )
            if not file_ids:
                return
            await self._delete(file_ids)
            logger.info("%s files deleted from the queue", len(file_ids))

    async def run_forever(self) -> None:
        while True:
            try:
                await self.run_once()
            except Exception:
                # Граница фоновой задачи: сбой базы или хранилища её не остановит.
                logger.exception("File cleanup failed")
            await asyncio.sleep(RETRY_INTERVAL_SECONDS)

    async def _delete(self, file_ids: Sequence[UUID]) -> None:
        # Повторное удаление безвредно, поэтому очередь не блокируем.
        await self._storage.delete(file_ids)
        async with self._session_factory() as session:
            await FileDeletionRepository(session).remove(file_ids)
            await session.commit()
