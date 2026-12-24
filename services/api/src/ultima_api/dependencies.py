from collections.abc import AsyncIterator
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ultima_api.exceptions import InvalidTokenError
from ultima_api.repositories.conversation import ConversationRepository
from ultima_api.security.tokens import AccessTokenVerifier
from ultima_api.services.chat import ChatService
from ultima_api.services.conversation import ConversationService


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    session_factory: async_sessionmaker[AsyncSession] = (
        request.app.state.session_factory
    )
    # Незакоммиченные изменения откатятся при выходе из блока.
    async with session_factory() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_conversation_service(session: SessionDep) -> ConversationService:
    return ConversationService(session, ConversationRepository(session))


ConversationServiceDep = Annotated[
    ConversationService, Depends(get_conversation_service)
]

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
