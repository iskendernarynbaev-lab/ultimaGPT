from collections.abc import Collection, Sequence
from datetime import timedelta
from typing import Any

from sqlalchemy import ColumnElement, and_, delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ultima_rag.models import Chunk, ConfluenceSpace, Document


class SyncRepository:
    """Очередь разделов на загрузку и их страницы. Транзакцией управляет сервис.

    Очередь – сама таблица разделов: отдельный брокер на таком объёме не нужен.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def claim(
        self, *, lease: timedelta, interval: timedelta
    ) -> ConfluenceSpace | None:
        """Занять раздел, которому пора загружаться, и назначить следующий срок."""
        space = ConfluenceSpace
        query = (
            select(space)
            .where(
                or_(
                    and_(
                        space.syncing_until.is_(None), space.next_sync_at <= func.now()
                    ),
                    # Прежний воркер упал и не отпустил раздел.
                    space.syncing_until < func.now(),
                )
            )
            .order_by(space.next_sync_at)
            .limit(1)
            # Несколько воркеров берут разные разделы и не ждут друг друга.
            .with_for_update(skip_locked=True)
        )
        claimed = await self._session.scalar(query)
        if claimed is not None:
            # Срок сдвигаем сейчас: просьба обновить во время загрузки не потеряется.
            await self._update(
                claimed,
                syncing_until=func.now() + lease,
                next_sync_at=func.now() + interval,
            )
        return claimed

    async def extend(self, space: ConfluenceSpace, lease: timedelta) -> bool:
        """Продлить занятость. False, если раздел убрали из выбранных.

        До конца транзакции строка раздела заблокирована: удалить его, пока
        сохраняется страница, нельзя.
        """
        return await self._update(space, syncing_until=func.now() + lease)

    async def finish(self, space: ConfluenceSpace) -> None:
        await self._update(
            space, syncing_until=None, synced_at=func.now(), sync_error=None
        )

    async def fail(
        self, space: ConfluenceSpace, error: str, retry_in: timedelta | None
    ) -> None:
        values: dict[str, Any] = {"syncing_until": None, "sync_error": error}
        if retry_in is not None:
            values["next_sync_at"] = func.least(
                ConfluenceSpace.next_sync_at, func.now() + retry_in
            )
        await self._update(space, **values)

    async def release(self, space: ConfluenceSpace) -> None:
        """Вернуть в очередь недогруженный раздел."""
        await self._update(space, syncing_until=None, next_sync_at=func.now())

    async def list_versions(self, space: ConfluenceSpace) -> dict[str, tuple[int, str]]:
        """Что уже загружено: страница → её версия и способ обработки."""
        query = select(
            Document.page_id, Document.version, Document.index_version
        ).where(_in_space(space))
        return {
            page_id: (version, index_version)
            for page_id, version, index_version in await self._session.execute(query)
        }

    async def replace_document(
        self, document: Document, chunks: Sequence[Chunk]
    ) -> None:
        await self._session.execute(
            delete(Document).where(
                Document.user_id == document.user_id,
                Document.site_id == document.site_id,
                Document.space_id == document.space_id,
                Document.page_id == document.page_id,
            )
        )
        self._session.add(document)
        await self._session.flush()
        self._session.add_all(chunks)
        await self._session.flush()

    async def delete_documents(
        self, space: ConfluenceSpace, page_ids: Collection[str]
    ) -> None:
        await self._session.execute(
            delete(Document).where(_in_space(space), Document.page_id.in_(page_ids))
        )

    async def _update(self, space: ConfluenceSpace, **values: Any) -> bool:
        query = (
            update(ConfluenceSpace)
            .where(
                ConfluenceSpace.user_id == space.user_id,
                ConfluenceSpace.site_id == space.site_id,
                ConfluenceSpace.space_id == space.space_id,
            )
            .values(**values)
            .returning(ConfluenceSpace.space_id)
            .execution_options(synchronize_session=False)
        )
        return await self._session.scalar(query) is not None


def _in_space(space: ConfluenceSpace) -> ColumnElement[bool]:
    return and_(
        Document.user_id == space.user_id,
        Document.site_id == space.site_id,
        Document.space_id == space.space_id,
    )
