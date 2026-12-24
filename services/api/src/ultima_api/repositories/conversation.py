from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from ultima_api.models import Conversation


class ConversationRepository:
    """Запросы к таблице диалогов. Транзакцией управляет сервис.

    Каждый запрос ограничен владельцем: чужой диалог неотличим от несуществующего.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, conversation: Conversation) -> None:
        self._session.add(conversation)
        await self._session.flush()

    async def get(
        self, user_id: UUID, conversation_id: UUID, *, for_update: bool = False
    ) -> Conversation | None:
        query = select(Conversation).where(
            Conversation.id == conversation_id, Conversation.user_id == user_id
        )
        if for_update:
            query = query.with_for_update()
        return await self._session.scalar(query)

    async def list_recent(
        self, user_id: UUID, *, limit: int, offset: int
    ) -> Sequence[Conversation]:
        query = (
            select(Conversation)
            .where(Conversation.user_id == user_id)
            .order_by(Conversation.created_at.desc(), Conversation.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return (await self._session.scalars(query)).all()

    async def delete(self, user_id: UUID, conversation_id: UUID) -> bool:
        """Вернуть True, если диалог существовал и был удалён."""
        query = (
            delete(Conversation)
            .where(Conversation.id == conversation_id, Conversation.user_id == user_id)
            .returning(Conversation.id)
        )
        return await self._session.scalar(query) is not None
