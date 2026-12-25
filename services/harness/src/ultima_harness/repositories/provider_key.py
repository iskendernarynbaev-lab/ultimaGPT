from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ultima_harness.models import KeyProvider, ProviderKey


class ProviderKeyRepository:
    """Запросы к таблице ключей. Транзакцией управляет сервис."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list(self, user_id: UUID) -> Sequence[ProviderKey]:
        query = select(ProviderKey).where(ProviderKey.user_id == user_id)
        return (await self._session.scalars(query)).all()

    async def get(self, user_id: UUID, provider: KeyProvider) -> ProviderKey | None:
        return await self._session.get(ProviderKey, (user_id, provider))

    async def save(
        self,
        user_id: UUID,
        provider: KeyProvider,
        *,
        encrypted_key: bytes,
        last_four: str,
    ) -> None:
        """Добавить ключ или заменить прежний."""
        values = {"encrypted_key": encrypted_key, "last_four": last_four}
        query = insert(ProviderKey).values(user_id=user_id, provider=provider, **values)
        await self._session.execute(
            query.on_conflict_do_update(
                index_elements=[ProviderKey.user_id, ProviderKey.provider],
                set_={**values, "updated_at": func.now()},
            )
        )

    async def delete(self, user_id: UUID, provider: KeyProvider) -> None:
        await self._session.execute(
            delete(ProviderKey).where(
                ProviderKey.user_id == user_id, ProviderKey.provider == provider
            )
        )
