"""Хранилище файлов в памяти: тот же клиент, что у S3, но без сервера."""

from collections.abc import Sequence
from uuid import UUID

import obstore
from obstore.store import MemoryStore

from ultima_api.exceptions import StorageUnavailableError
from ultima_api.storage import FileStorage


class FakeStorage(FileStorage):
    def __init__(self) -> None:
        self._memory = MemoryStore()
        super().__init__(self._memory)
        self.broken = False

    async def save(self, file_id: UUID, content: bytes) -> None:
        self._check()
        await super().save(file_id, content)

    async def read(self, file_id: UUID) -> bytes:
        self._check()
        return await super().read(file_id)

    async def delete(self, file_ids: Sequence[UUID]) -> None:
        self._check()
        await super().delete(file_ids)

    def names(self) -> list[str]:
        # Один из вариантов list возвращает таблицы pyarrow, а он не установлен.
        pages = obstore.list(self._memory)  # pyright: ignore[reportUnknownMemberType]
        return [item["path"] for page in pages for item in page]

    def lose_everything(self) -> None:
        obstore.delete(self._memory, self.names())

    def _check(self) -> None:
        if self.broken:
            raise StorageUnavailableError
