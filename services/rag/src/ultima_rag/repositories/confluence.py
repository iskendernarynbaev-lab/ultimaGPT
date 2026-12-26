from collections.abc import Sequence
from typing import Any
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ultima_rag.models import ConfluenceConnection, ConfluenceSpace


class ConfluenceRepository:
    """Запросы к подключениям и выбранным разделам. Транзакцией управляет сервис."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(
        self, user_id: UUID, *, for_update: bool = False
    ) -> ConfluenceConnection | None:
        query = select(ConfluenceConnection).where(
            ConfluenceConnection.user_id == user_id
        )
        if for_update:
            query = query.with_for_update()
        return await self._session.scalar(query)

    async def save(self, user_id: UUID, **values: Any) -> None:
        """Добавить подключение или заменить прежнее."""
        query = insert(ConfluenceConnection).values(user_id=user_id, **values)
        await self._session.execute(
            query.on_conflict_do_update(
                index_elements=[ConfluenceConnection.user_id], set_=values
            )
        )

    async def delete(self, user_id: UUID) -> None:
        await self._session.execute(
            delete(ConfluenceConnection).where(ConfluenceConnection.user_id == user_id)
        )

    async def list_spaces(self, user_id: UUID) -> Sequence[ConfluenceSpace]:
        query = select(ConfluenceSpace).where(ConfluenceSpace.user_id == user_id)
        return (await self._session.scalars(query)).all()

    async def add_spaces(self, spaces: Sequence[ConfluenceSpace]) -> None:
        self._session.add_all(spaces)
        await self._session.flush()

    async def remove_spaces(self, spaces: Sequence[ConfluenceSpace]) -> None:
        for space in spaces:
            await self._session.delete(space)
        await self._session.flush()
