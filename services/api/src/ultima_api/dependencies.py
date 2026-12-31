from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ultima_api.exceptions import InvalidTokenError
from ultima_api.repositories.agent import AgentRepository
from ultima_api.repositories.attachment import AttachmentRepository
from ultima_api.repositories.conversation import ConversationRepository
from ultima_api.security.tokens import AccessTokenVerifier
from ultima_api.services.agent import AgentService
from ultima_api.services.attachment import AttachmentService
from ultima_api.services.chat import ChatService
from ultima_api.services.conversation import ConversationService
from ultima_api.services.file_cleanup import FileCleanup
from ultima_api.services.usage import UsageService
from ultima_api.storage import FileStorage


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    session_factory: async_sessionmaker[AsyncSession] = (
        request.app.state.session_factory
    )
    # Незакоммиченные изменения откатятся при выходе из блока.
    async with session_factory() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_file_storage(request: Request) -> FileStorage:
    return request.app.state.file_storage


FileStorageDep = Annotated[FileStorage, Depends(get_file_storage)]


def get_file_cleanup(request: Request) -> FileCleanup:
    return request.app.state.file_cleanup


FileCleanupDep = Annotated[FileCleanup, Depends(get_file_cleanup)]


def get_conversation_service(
    session: SessionDep, cleanup: FileCleanupDep
) -> ConversationService:
    return ConversationService(
        session,
        ConversationRepository(session),
        AttachmentRepository(session),
        AgentRepository(session),
        cleanup,
    )


ConversationServiceDep = Annotated[
    ConversationService, Depends(get_conversation_service)
]


def get_agent_service(session: SessionDep) -> AgentService:
    return AgentService(session, AgentRepository(session))


AgentServiceDep = Annotated[AgentService, Depends(get_agent_service)]


def get_attachment_service(
    session: SessionDep, storage: FileStorageDep, cleanup: FileCleanupDep
) -> AttachmentService:
    return AttachmentService(session, AttachmentRepository(session), storage, cleanup)


AttachmentServiceDep = Annotated[AttachmentService, Depends(get_attachment_service)]


def get_usage_service(session: SessionDep) -> UsageService:
    return UsageService(session)


UsageServiceDep = Annotated[UsageService, Depends(get_usage_service)]

# auto_error=False: ответ об ошибке формируем сами, одинаково для всех случаев.
bearer = HTTPBearer(auto_error=False)


def get_access_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> str:
    if credentials is None:
        raise InvalidTokenError
    return credentials.credentials


AccessTokenDep = Annotated[str, Depends(get_access_token)]


def get_current_user_id(request: Request, access_token: AccessTokenDep) -> UUID:
    verifier: AccessTokenVerifier = request.app.state.token_verifier
    return verifier.verify(access_token)


CurrentUserIdDep = Annotated[UUID, Depends(get_current_user_id)]


def get_chat_service(request: Request) -> ChatService:
    return request.app.state.chat_service


ChatServiceDep = Annotated[ChatService, Depends(get_chat_service)]
