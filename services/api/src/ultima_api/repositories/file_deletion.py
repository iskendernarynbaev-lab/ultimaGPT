from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ultima_api.models import FileDeletion
from ultima_api.repositories.conditions import is_one_of


class FileDeletionRepository:
    """Очередь файлов, которые осталось удалить из хранилища."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, file_ids: Sequence[UUID]) -> None:
        await self._session.execute(
            insert(FileDeletion).on_conflict_do_nothing(),
            [{"file_id": file_id} for file_id in file_ids],
        )

    async def list_oldest(self, *, limit: int) -> Sequence[UUID]:
        query = (
            select(FileDeletion.file_id).order_by(FileDeletion.created_at).limit(limit)
        )
        return (await self._session.scalars(query)).all()

    async def remove(self, file_ids: Sequence[UUID]) -> None:
        await self._session.execute(
            delete(FileDeletion).where(is_one_of(FileDeletion.file_id, file_ids))
        )
