from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from ultima_api.repositories.attachment import AttachmentRepository
from ultima_api.repositories.conversation import ConversationRepository


@dataclass(frozen=True, slots=True)
class Usage:
    conversations: int
    files: int
    files_size: int


class UsageService:
    def __init__(self, session: AsyncSession) -> None:
        self._conversations = ConversationRepository(session)
        self._attachments = AttachmentRepository(session)

    async def get(self, user_id: UUID) -> Usage:
        files, files_size = await self._attachments.count(user_id)
        return Usage(await self._conversations.count(user_id), files, files_size)
