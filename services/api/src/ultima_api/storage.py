"""Файлы пользователей в хранилище с API S3. В базе остаётся только их описание."""

import logging
from collections.abc import Sequence
from datetime import timedelta
from uuid import UUID

import obstore
from obstore.exceptions import BaseError
from obstore.store import ObjectStore, S3Store

from ultima_api.config import StorageSettings
from ultima_api.exceptions import StorageUnavailableError, StoredFileMissingError

logger = logging.getLogger(__name__)

# Файлы до 1 МБ. Дольше ждать нет смысла: пользователь смотрит на экран.
TIMEOUT = timedelta(seconds=10)


def create_s3_store(settings: StorageSettings) -> S3Store:
    return S3Store(
        settings.bucket,
        endpoint=settings.endpoint_url,
        region=settings.region,
        access_key_id=settings.access_key,
        secret_access_key=settings.secret_key.get_secret_value(),
        # Бакет в пути, а не в имени хоста: у локального сервера нет поддоменов.
        virtual_hosted_style_request=False,
        client_options={
            "allow_http": settings.endpoint_url.startswith("http://"),
            "connect_timeout": timedelta(seconds=3),
            "timeout": TIMEOUT,
        },
        retry_config={"max_retries": 2, "retry_timeout": TIMEOUT},
    )


class FileStorage:
    def __init__(self, store: ObjectStore) -> None:
        self._store = store

    async def save(self, file_id: UUID, content: bytes) -> None:
        try:
            await obstore.put_async(self._store, _path(file_id), content)
        except BaseError as error:
            raise StorageUnavailableError from error

    async def read(self, file_id: UUID) -> bytes:
        try:
            result = await obstore.get_async(self._store, _path(file_id))
            return bytes(await result.bytes_async())
        except FileNotFoundError as error:
            raise StoredFileMissingError(file_id) from error
        except BaseError as error:
            raise StorageUnavailableError from error

    async def delete(self, file_ids: Sequence[UUID]) -> None:
        """Удалить файлы. Те, которых уже нет, не ошибка."""
        if not file_ids:
            return
        try:
            await obstore.delete_async(self._store, [_path(id_) for id_ in file_ids])
        except FileNotFoundError:
            # Так отвечает хранилище в памяти, S3 об этом не сообщает.
            logger.info("Some of %s files are already deleted", len(file_ids))
        except BaseError as error:
            raise StorageUnavailableError from error

    async def discard(self, file_ids: Sequence[UUID]) -> None:
        """Удалить файлы, на которые в базе уже никто не ссылается.

        Сбой здесь не мешает пользователю: файлы недоступны и лишь занимают место.
        """
        try:
            await self.delete(file_ids)
        except StorageUnavailableError:
            logger.exception("Files are left in storage: %s", [*map(str, file_ids)])


def _path(file_id: UUID) -> str:
    # Имя от пользователя в путь не попадает: оно может совпасть или быть любым.
    return f"attachments/{file_id}"
