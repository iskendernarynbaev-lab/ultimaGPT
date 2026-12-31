from typing import Annotated, Any
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ultima_harness.agent.approvals import Approvals
from ultima_harness.agent.prompts import AgentProfile, build_system_prompt
from ultima_harness.agent.runner import AgentRunner
from ultima_harness.exceptions import InvalidTokenError
from ultima_harness.llm.catalog import ModelCatalog
from ultima_harness.llm.factory import LanguageModelFactory
from ultima_harness.schemas.run import RunRequest
from ultima_harness.security.tokens import AccessTokenVerifier, CurrentUser
from ultima_harness.services.key import KeyService
from ultima_harness.tools.base import Tool, ToolRegistry
from ultima_harness.tools.current_time import CURRENT_TIME
from ultima_harness.tools.files import create_file_tools
from ultima_harness.tools.search_documents import create_search_documents

# auto_error=False: ответ об ошибке формируем сами, одинаково для всех случаев.
bearer = HTTPBearer(auto_error=False)


def get_access_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> str:
    if credentials is None:
        raise InvalidTokenError
    return credentials.credentials


AccessTokenDep = Annotated[str, Depends(get_access_token)]


def get_current_user(request: Request, access_token: AccessTokenDep) -> CurrentUser:
    verifier: AccessTokenVerifier = request.app.state.token_verifier
    return verifier.verify(access_token)


CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]


def get_current_user_id(user: CurrentUserDep) -> UUID:
    return user.id


CurrentUserIdDep = Annotated[UUID, Depends(get_current_user_id)]


def get_approvals(request: Request) -> Approvals:
    return request.app.state.approvals


ApprovalsDep = Annotated[Approvals, Depends(get_approvals)]


def get_agent_runner(
    request: Request,
    payload: RunRequest,
    user: CurrentUserDep,
    access_token: AccessTokenDep,
    approvals: ApprovalsDep,
) -> AgentRunner:
    """Свой набор инструментов на запуск: поиск идёт от имени этого пользователя."""
    state = request.app.state
    # Папка одна на весь сервер, а зарегистрироваться может любой.
    workspace = state.workspace if user.is_admin else None
    agent = payload.agent and AgentProfile(
        name=payload.agent.name,
        instructions=payload.agent.instructions,
        search_documents=payload.agent.search_documents,
        files=payload.agent.files if workspace else "none",
    )
    tools: list[Tool[Any]] = [CURRENT_TIME]
    if agent is None or agent.search_documents:
        tools.append(create_search_documents(state.rag, access_token))
    if workspace and agent and agent.files != "none":
        can_write = agent.files == "write"
        tools += create_file_tools(workspace, can_write=can_write)
    return AgentRunner(
        tools=ToolRegistry(tools),
        max_turns=state.max_turns,
        system_prompt=build_system_prompt(agent),
        approvals=approvals,
        user_id=user.id,
    )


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
