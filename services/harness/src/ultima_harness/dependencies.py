from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ultima_harness.agent.runner import AgentRunner
from ultima_harness.exceptions import InvalidTokenError
from ultima_harness.security.tokens import AccessTokenVerifier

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


def get_agent_runner(request: Request) -> AgentRunner:
    return request.app.state.agent_runner


AgentRunnerDep = Annotated[AgentRunner, Depends(get_agent_runner)]
