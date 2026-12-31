import logging
from collections.abc import Callable, Collection
from datetime import timedelta
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ultima_rag.confluence import Page, Site
from ultima_rag.embeddings import EmbeddingClient
from ultima_rag.exceptions import (
    ConfluenceUnavailableError,
    EmbeddingsUnavailableError,
    PageUnavailableError,
    ReconnectRequiredError,
    ServiceError,
    SpaceUnavailableError,
)
from ultima_rag.indexing.chunks import split_page
from ultima_rag.indexing.version import get_index_version
from ultima_rag.models import Chunk, ConfluenceSpace, Document
from ultima_rag.repositories.confluence import ConfluenceRepository
from ultima_rag.repositories.sync import SyncRepository
from ultima_rag.services.access import ConfluenceAccess

logger = logging.getLogger(__name__)

SYNC_INTERVAL = timedelta(minutes=15)
RETRY_INTERVAL = timedelta(minutes=1)
# Продлевается после каждой страницы, поэтому важна только самая долгая из них.
LEASE = timedelta(minutes=10)

# Пройдёт само, поэтому пробуем раньше обычного срока.
TEMPORARY = (ConfluenceUnavailableError, EmbeddingsUnavailableError)


class _InterruptedError(Exception):
    """Воркер останавливается."""


class _SpaceRemovedError(Exception):
    """Раздел убрали из выбранных, пока он загружался."""


class SyncService:
    """Загрузка страниц выбранных разделов в индекс.

    Каждая страница сохраняется отдельно: после сбоя работа продолжится с того же
    места. Пока ждём Confluence и модель, соединение с базой не занято.
    """

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        access: ConfluenceAccess,
        embeddings: EmbeddingClient,
    ) -> None:
        self._session_factory = session_factory
        self._access = access
        self._embeddings = embeddings
        self._index_version = get_index_version(embeddings.model)

    async def sync_next(self, should_stop: Callable[[], bool] = lambda: False) -> bool:
        """Загрузить один раздел из очереди. False, если загружать нечего."""
        async with self._session_factory() as session:
            space = await SyncRepository(session).claim(
                lease=LEASE, interval=SYNC_INTERVAL
            )
            await session.commit()
        if space is None:
            return False

        try:
            await self._sync(space, should_stop)
        except _SpaceRemovedError:
            logger.info("Space %s was removed during sync", space.space_id)
        except _InterruptedError:
            async with self._session_factory() as session:
                await SyncRepository(session).release(space)
                await session.commit()
        except ServiceError as error:
            logger.warning("Sync of space %s failed: %s", space.space_id, error.code)
            await self._fail(space, error.code, temporary=isinstance(error, TEMPORARY))
        except Exception:
            # Граница фоновой задачи: один раздел не должен остановить остальные.
            logger.exception("Sync of space %s failed", space.space_id)
            await self._fail(space, "internal", temporary=True)
        return True

    async def _sync(
        self, space: ConfluenceSpace, should_stop: Callable[[], bool]
    ) -> None:
        client = self._access.require_client()
        site = await self._get_site(space)
        token = await self._access.get_token(space.user_id)
        try:
            pages = await client.list_pages(token, site, space.space_id)
        except SpaceUnavailableError:
            # Доступа больше нет: загруженное раньше тоже нельзя показывать.
            await self._forget_missing(space, [])
            raise
        async with self._session_factory() as session:
            known = await SyncRepository(session).list_versions(space)

        # Сначала удаление: закрытая страница не ждёт, пока загрузятся остальные.
        await self._forget_missing(space, pages)
        changed = [
            page
            for page in pages
            if known.get(page.id) != (page.version, self._index_version)
        ]
        for page in changed:
            if should_stop():
                raise _InterruptedError
            await self._load_page(space, site, page)

        async with self._session_factory() as session:
            await SyncRepository(session).finish(space)
            await session.commit()
        logger.info(
            "Space %s synced: %s pages, %s updated",
            space.space_id,
            len(pages),
            len(changed),
        )

    async def _load_page(self, space: ConfluenceSpace, site: Site, page: Page) -> None:
        # Токен берём для каждой страницы: большой раздел грузится дольше его срока.
        token = await self._access.get_token(space.user_id)
        client = self._access.require_client()
        try:
            storage = await client.get_page_content(token, site, page.id)
        except PageUnavailableError:
            # Удалили, пока шла загрузка.
            await self._delete(space, [page.id])
            return
        chunks = split_page(page.title, storage)
        vectors = await self._embeddings.embed([chunk.text for chunk in chunks])
        document = Document(
            user_id=space.user_id,
            site_id=space.site_id,
            space_id=space.space_id,
            page_id=page.id,
            version=page.version,
            index_version=self._index_version,
            title=page.title,
            url=page.url,
        )
        async with self._session_factory() as session:
            repository = SyncRepository(session)
            if not await repository.extend(space, LEASE):
                raise _SpaceRemovedError
            # id нужен кускам, а база назначила бы его только при сохранении.
            document.id = uuid4()
            await repository.replace_document(
                document,
                [
                    Chunk(
                        document_id=document.id,
                        position=position,
                        context=chunk.context,
                        content=chunk.content,
                        embedding=vector,
                    )
                    for position, (chunk, vector) in enumerate(
                        zip(chunks, vectors, strict=True)
                    )
                ],
            )
            await session.commit()

    async def _get_site(self, space: ConfluenceSpace) -> Site:
        async with self._session_factory() as session:
            connection = await ConfluenceRepository(session).get(space.user_id)
        if connection is None:
            raise ReconnectRequiredError
        for site in connection.sites:
            if site["id"] == space.site_id:
                return Site.model_validate(site)
        raise SpaceUnavailableError

    async def _forget_missing(self, space: ConfluenceSpace, pages: list[Page]) -> None:
        async with self._session_factory() as session:
            known = await SyncRepository(session).list_versions(space)
        await self._delete(space, known.keys() - {page.id for page in pages})

    async def _delete(self, space: ConfluenceSpace, page_ids: Collection[str]) -> None:
        if not page_ids:
            return
        async with self._session_factory() as session:
            await SyncRepository(session).delete_documents(space, page_ids)
            await session.commit()

    async def _fail(
        self, space: ConfluenceSpace, code: str, *, temporary: bool
    ) -> None:
        async with self._session_factory() as session:
            await SyncRepository(session).fail(
                space, code, RETRY_INTERVAL if temporary else None
            )
            await session.commit()
