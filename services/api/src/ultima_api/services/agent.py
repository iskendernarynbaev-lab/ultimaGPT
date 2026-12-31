import logging
from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from ultima_api.exceptions import AgentNotFoundError
from ultima_api.models import Agent
from ultima_api.repositories.agent import AgentRepository

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class AgentSettings:
    name: str
    color: str
    instructions: str
    model: str
    search_documents: bool
    files: str


class AgentService:
    """Агенты пользователя. Здесь проходят границы транзакций."""

    def __init__(self, session: AsyncSession, agents: AgentRepository) -> None:
        self._session = session
        self._agents = agents

    async def create(self, user_id: UUID, settings: AgentSettings) -> Agent:
        agent = Agent(user_id=user_id)
        _apply(agent, settings)
        await self._agents.add(agent)
        await self._session.commit()
        logger.info("Agent %s created", agent.id)
        return agent

    async def list_all(self, user_id: UUID) -> Sequence[Agent]:
        return await self._agents.list_all(user_id)

    async def update(
        self, user_id: UUID, agent_id: UUID, settings: AgentSettings
    ) -> Agent:
        agent = await self._get(user_id, agent_id)
        _apply(agent, settings)
        await self._session.commit()
        return agent

    async def delete(self, user_id: UUID, agent_id: UUID) -> None:
        """Диалоги агента остаются и становятся обычными."""
        await self._agents.delete(await self._get(user_id, agent_id))
        await self._session.commit()
        logger.info("Agent %s deleted", agent_id)

    async def _get(self, user_id: UUID, agent_id: UUID) -> Agent:
        agent = await self._agents.get(user_id, agent_id)
        if agent is None:
            raise AgentNotFoundError(agent_id)
        return agent


def _apply(agent: Agent, settings: AgentSettings) -> None:
    agent.name = settings.name
    agent.color = settings.color
    agent.instructions = settings.instructions
    agent.model = settings.model
    agent.search_documents = settings.search_documents
    agent.files = settings.files
