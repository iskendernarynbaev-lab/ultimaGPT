import logging
from collections.abc import Sequence
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from ultima_api.exceptions import ConversationNotFoundError
from ultima_api.models import Conversation
from ultima_api.repositories.conversation import ConversationRepository

logger = logging.getLogger(__name__)


class ConversationService:
    """Сценарии работы с диалогами. Здесь проходят границы транзакций."""

    def __init__(
        self, session: AsyncSession, conversations: ConversationRepository
    ) -> None:
        self._session = session
        self._conversations = conversations

    async def create(self, user_id: UUID, title: str) -> Conversation:
        conversation = Conversation(user_id=user_id, title=title)
        await self._conversations.add(conversation)
        await self._session.commit()
        logger.info("Conversation %s created", conversation.id)
        return conversation

    async def get(self, user_id: UUID, conversation_id: UUID) -> Conversation:
        conversation = await self._conversations.get(user_id, conversation_id)
        if conversation is None:
            raise ConversationNotFoundError(conversation_id)
        return conversation

    async def list_recent(
        self, user_id: UUID, *, limit: int, offset: int
    ) -> Sequence[Conversation]:
        return await self._conversations.list_recent(
            user_id, limit=limit, offset=offset
        )

    async def delete(self, user_id: UUID, conversation_id: UUID) -> None:
        if not await self._conversations.delete(user_id, conversation_id):
            raise ConversationNotFoundError(conversation_id)
        await self._session.commit()
        logger.info("Conversation %s deleted", conversation_id)
