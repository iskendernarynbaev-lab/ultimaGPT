from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ultima_harness.agent.runner import AgentRunner
from ultima_harness.exceptions import InvalidTokenError
from ultima_harness.llm.catalog import ModelCatalog
from ultima_harness.llm.factory import LanguageModelFactory
from ultima_harness.security.tokens import AccessTokenVerifier
from ultima_harness.services.key import KeyService

# auto_error=False: ответ об ошибке формируем сами, одинаково для всех случаев.
bearer = HTTPBearer(auto_error=False)


def get_current_user_id(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> UUID:
    if credentials is None:
        raise InvalidTokenError
    verifier: AccessTokenVerifier = request.app.state.token_verifier
    return verifier.verify(credentials.credentials)


CurrentUserIdDep = Annotated[UUID, Depends(get_current_user_id)]


def get_agent_runner(request: Request) -> AgentRunner:
    return request.app.state.agent_runner


AgentRunnerDep = Annotated[AgentRunner, Depends(get_agent_runner)]


def get_catalog(request: Request) -> ModelCatalog:
    return request.app.state.catalog


CatalogDep = Annotated[ModelCatalog, Depends(get_catalog)]


def get_model_factory(request: Request) -> LanguageModelFactory:
    return request.app.state.model_factory


ModelFactoryDep = Annotated[LanguageModelFactory, Depends(get_model_factory)]


def get_key_service(request: Request, models: ModelFactoryDep) -> KeyService:
    state = request.app.state
    return KeyService(state.session_factory, state.cipher, models)


KeyServiceDep = Annotated[KeyService, Depends(get_key_service)]
