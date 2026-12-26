from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import with_expression

from ultima_api.models import Attachment, Conversation, Message
from ultima_api.repositories.conditions import is_one_of


class ConversationRepository:
    """Запросы к таблице диалогов. Транзакцией управляет сервис.

    Каждый запрос ограничен владельцем: чужой диалог неотличим от несуществующего.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, conversation: Conversation) -> None:
        self._session.add(conversation)
        await self._session.flush()

    async def count(self, user_id: UUID) -> int:
        query = select(func.count(Conversation.id)).where(
            Conversation.user_id == user_id
        )
        return await self._session.scalar(query) or 0

    async def lock(self, user_id: UUID, ids: Sequence[UUID] | None) -> Sequence[UUID]:
        """Заблокировать диалоги до конца транзакции, при ids=None все."""
        query = (
            select(Conversation.id)
            .where(Conversation.user_id == user_id)
            # Единый порядок: два встречных удаления не заблокируют друг друга.
            .order_by(Conversation.id)
            .with_for_update()
        )
        if ids is not None:
            query = query.where(is_one_of(Conversation.id, ids))
        return (await self._session.scalars(query)).all()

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
        file_count = (
            select(func.count(Attachment.id))
            .join(Message, Message.id == Attachment.message_id)
            .where(
                Message.conversation_id == Conversation.id,
                Attachment.deleted_at.is_(None),
            )
            .correlate(Conversation)
            .scalar_subquery()
        )
        query = (
            select(Conversation)
            .options(with_expression(Conversation.file_count, file_count))
            .where(Conversation.user_id == user_id)
            .order_by(Conversation.created_at.desc(), Conversation.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return (await self._session.scalars(query)).all()

    async def delete(self, ids: Sequence[UUID]) -> None:
        """Удалить диалоги, которые вернул lock(): владельца проверяет он."""
        await self._session.execute(
            delete(Conversation).where(is_one_of(Conversation.id, ids))
        )
