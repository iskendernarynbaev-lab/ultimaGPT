from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ultima_api.models import Agent


class AgentRepository:
    """Запросы к таблице агентов. Каждый ограничен владельцем."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, agent: Agent) -> None:
        self._session.add(agent)
        await self._session.flush()

    async def get(self, user_id: UUID, agent_id: UUID) -> Agent | None:
        query = select(Agent).where(Agent.id == agent_id, Agent.user_id == user_id)
        return await self._session.scalar(query)

    async def list_all(self, user_id: UUID) -> Sequence[Agent]:
        query = (
            select(Agent)
            .where(Agent.user_id == user_id)
            .order_by(Agent.created_at, Agent.id)
        )
        return (await self._session.scalars(query)).all()

    async def delete(self, agent: Agent) -> None:
        await self._session.delete(agent)
        await self._session.flush()
