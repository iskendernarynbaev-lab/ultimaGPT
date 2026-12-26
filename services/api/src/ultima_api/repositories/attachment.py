from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import Select, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ultima_api.models import Attachment, Conversation, Message
from ultima_api.repositories.conditions import is_one_of


@dataclass(frozen=True, slots=True)
class StoredFile:
    id: UUID
    name: str
    size: int
    created_at: datetime
    conversation_id: UUID
    conversation_title: str


class AttachmentRepository:
    """Запросы к описаниям файлов. Сами файлы лежат в FileStorage.

    Удалённый файл виден только в сообщении, здесь его как будто нет.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, user_id: UUID, attachment_id: UUID) -> Attachment | None:
        """Чужой файл неотличим от несуществующего."""
        query = _owned(select(Attachment), user_id).where(
            Attachment.id == attachment_id
        )
        return await self._session.scalar(query)

    async def list_recent(
        self, user_id: UUID, *, limit: int, offset: int
    ) -> Sequence[StoredFile]:
        columns = select(
            Attachment.id,
            Attachment.name,
            Attachment.size,
            Message.created_at,
            Conversation.id,
            Conversation.title,
        )
        query = (
            _owned(columns, user_id)
            .order_by(Message.position.desc(), Attachment.position)
            .limit(limit)
            .offset(offset)
        )
        rows = await self._session.execute(query)
        return [StoredFile(*row) for row in rows]

    async def count(self, user_id: UUID) -> tuple[int, int]:
        """Число файлов и их общий размер."""
        columns = select(
            func.count(Attachment.id), func.coalesce(func.sum(Attachment.size), 0)
        )
        result = await self._session.execute(_owned(columns, user_id))
        files, size = result.one()
        return files, size

    async def list_ids(self, conversation_ids: Sequence[UUID]) -> Sequence[UUID]:
        query = (
            select(Attachment.id)
            .join(Message, Message.id == Attachment.message_id)
            .where(
                is_one_of(Message.conversation_id, conversation_ids),
                Attachment.deleted_at.is_(None),
            )
        )
        return (await self._session.scalars(query)).all()

    async def mark_deleted(
        self, user_id: UUID, ids: Sequence[UUID] | None
    ) -> Sequence[UUID]:
        """Отметить файлы удалёнными, при ids=None все. Вернуть, какие отмечены."""
        owned = _owned(select(Attachment.id), user_id)
        if ids is not None:
            owned = owned.where(is_one_of(Attachment.id, ids))
        query = (
            update(Attachment)
            .where(Attachment.id.in_(owned))
            .values(deleted_at=func.now())
            .returning(Attachment.id)
        )
        return (await self._session.scalars(query)).all()


def _owned[*Columns](query: Select[*Columns], user_id: UUID) -> Select[*Columns]:
    return (
        query.join(Message, Message.id == Attachment.message_id)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(Conversation.user_id == user_id, Attachment.deleted_at.is_(None))
    )
