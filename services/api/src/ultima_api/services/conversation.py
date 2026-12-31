import logging
from collections.abc import Sequence
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from ultima_api.exceptions import AgentNotFoundError, ConversationNotFoundError
from ultima_api.models import Conversation
from ultima_api.repositories.agent import AgentRepository
from ultima_api.repositories.attachment import AttachmentRepository
from ultima_api.repositories.conversation import ConversationRepository
from ultima_api.services.file_cleanup import FileCleanup

logger = logging.getLogger(__name__)


class ConversationService:
    """Сценарии работы с диалогами. Здесь проходят границы транзакций."""

    def __init__(
        self,
        session: AsyncSession,
        conversations: ConversationRepository,
        attachments: AttachmentRepository,
        agents: AgentRepository,
        cleanup: FileCleanup,
    ) -> None:
        self._session = session
        self._conversations = conversations
        self._attachments = attachments
        self._agents = agents
        self._cleanup = cleanup

    async def create(
        self, user_id: UUID, title: str, agent_id: UUID | None
    ) -> Conversation:
        if agent_id and await self._agents.get(user_id, agent_id) is None:
            raise AgentNotFoundError(agent_id)
        conversation = Conversation(user_id=user_id, title=title, agent_id=agent_id)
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
        if not await self.delete_many(user_id, [conversation_id]):
            raise ConversationNotFoundError(conversation_id)

    async def delete_many(self, user_id: UUID, ids: Sequence[UUID] | None) -> int:
        """Удалить диалоги вместе с файлами, при ids=None все."""
        # Блокировка: иначе между списком файлов и удалением мог бы появиться новый.
        found = await self._conversations.lock(user_id, ids)
        file_ids = await self._attachments.list_ids(found)
        await self._conversations.delete(found)
        await self._cleanup.schedule(self._session, file_ids)
        await self._session.commit()
        await self._cleanup.purge(file_ids)
        logger.info("%s conversations deleted", len(found))
        return len(found)
