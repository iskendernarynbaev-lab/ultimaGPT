from collections.abc import Sequence
from datetime import timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ultima_api.models import Message, MessageStatus


class MessageRepository:
    """Запросы к таблице сообщений. Транзакцией управляет сервис.

    Владельца не проверяет: сервис сначала получает диалог по user_id.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, message: Message) -> None:
        self._session.add(message)
        await self._session.flush()

    async def list_latest(
        self, conversation_id: UUID, *, limit: int, before: int | None = None
    ) -> Sequence[Message]:
        """Последние сообщения (или последние перед before) от старых к новым."""
        query = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.position.desc())
            .limit(limit)
            .options(selectinload(Message.attachments))
        )
        if before is not None:
            query = query.where(Message.position < before)
        return (await self._session.scalars(query)).all()[::-1]

    async def has_running(self, conversation_id: UUID) -> bool:
        query = select(Message.id).where(
            Message.conversation_id == conversation_id,
            Message.status == MessageStatus.RUNNING,
        )
        return await self._session.scalar(query) is not None

    async def fail_abandoned(self, conversation_id: UUID, *, age: timedelta) -> None:
        """Завершить ответы, которые остались после падения сервиса."""
        query = (
            update(Message)
            .where(
                Message.conversation_id == conversation_id,
                Message.status == MessageStatus.RUNNING,
                Message.created_at < func.now() - age,
            )
            .values(status=MessageStatus.FAILED)
        )
        await self._session.execute(query)

    async def finish(self, message_id: UUID, **values: Any) -> bool:
        """Записать итог ответа. False, если он уже завершён или удалён."""
        query = (
            update(Message)
            .where(Message.id == message_id, Message.status == MessageStatus.RUNNING)
            .values(**values)
            .returning(Message.id)
        )
        return await self._session.scalar(query) is not None
