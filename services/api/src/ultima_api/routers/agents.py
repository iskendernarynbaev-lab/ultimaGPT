from collections.abc import Sequence
from uuid import UUID

from fastapi import APIRouter, status

from ultima_api.dependencies import AgentServiceDep, CurrentUserIdDep
from ultima_api.models import Agent
from ultima_api.schemas.agent import AgentResponse, AgentWrite
from ultima_api.schemas.error import ErrorResponse
from ultima_api.services.agent import AgentSettings

router = APIRouter(prefix="/agents", tags=["agents"])


@router.post("", status_code=status.HTTP_201_CREATED, response_model=AgentResponse)
async def create_agent(
    payload: AgentWrite, user_id: CurrentUserIdDep, service: AgentServiceDep
) -> Agent:
    return await service.create(user_id, _to_settings(payload))


@router.get("", response_model=list[AgentResponse])
async def list_agents(
    user_id: CurrentUserIdDep, service: AgentServiceDep
) -> Sequence[Agent]:
    return await service.list_all(user_id)


@router.put(
    "/{agent_id}",
    response_model=AgentResponse,
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
)
async def update_agent(
    agent_id: UUID,
    payload: AgentWrite,
    user_id: CurrentUserIdDep,
    service: AgentServiceDep,
) -> Agent:
    return await service.update(user_id, agent_id, _to_settings(payload))


@router.delete(
    "/{agent_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
)
async def delete_agent(
    agent_id: UUID, user_id: CurrentUserIdDep, service: AgentServiceDep
) -> None:
    """Удалить агента. Его диалоги остаются."""
    await service.delete(user_id, agent_id)


def _to_settings(payload: AgentWrite) -> AgentSettings:
    return AgentSettings(
        name=payload.name,
        color=payload.color,
        instructions=payload.instructions,
        model=payload.model,
        search_documents=payload.search_documents,
        files=payload.files,
    )
