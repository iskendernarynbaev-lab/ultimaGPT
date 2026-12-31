import logging
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ultima_rag.confluence import Site, Space
from ultima_rag.exceptions import (
    NoSitesError,
    ReconnectRequiredError,
    UnknownSpaceError,
)
from ultima_rag.models import ConfluenceConnection, ConfluenceSpace
from ultima_rag.repositories.confluence import ConfluenceRepository, SpaceSync
from ultima_rag.services.access import ConfluenceAccess

logger = logging.getLogger(__name__)

# Номер раздела уникален только внутри своего сайта.
type SpaceRef = tuple[str, str]


@dataclass(frozen=True, slots=True)
class SpaceChoice:
    space: Space
    selected: bool


class ConfluenceService:
    """Подключение пользователя к Confluence и выбор разделов.

    Пока ждём Atlassian, соединение с базой не занято. Исключение – обновление
    токена, см. ConfluenceAccess.
    """

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        access: ConfluenceAccess,
    ) -> None:
        self._session_factory = session_factory
        self._access = access

    @property
    def client_id(self) -> str | None:
        return self._access.client_id

    async def list_sites(self, user_id: UUID) -> list[Site] | None:
        """Подключённые сайты. None, если Confluence не подключён."""
        async with self._session_factory() as session:
            connection = await ConfluenceRepository(session).get(user_id)
        return _sites(connection) if connection else None

    async def connect(
        self, user_id: UUID, *, code: str, redirect_uri: str
    ) -> list[Site]:
        client = self._access.require_client()
        tokens = await client.exchange(code=code, redirect_uri=redirect_uri)
        sites = await client.list_sites(tokens.access)
        if not sites:
            raise NoSitesError
        async with self._session_factory() as session:
            repository = ConfluenceRepository(session)
            await repository.save(
                user_id,
                **self._access.encrypt(user_id, tokens),
                sites=[site.model_dump() for site in sites],
            )
            # Подключить могли другой аккаунт: чужие разделы ему не видны.
            available = {site.id for site in sites}
            await repository.remove_spaces(
                [
                    space
                    for space in await repository.list_spaces(user_id)
                    if space.site_id not in available
                ]
            )
            # Новому доступу может быть видно другое: перечитываем всё.
            await repository.request_sync(user_id)
            await session.commit()
        logger.info("User %s connected Confluence, %s sites", user_id, len(sites))
        return sites

    async def disconnect(self, user_id: UUID) -> None:
        async with self._session_factory() as session:
            await ConfluenceRepository(session).delete(user_id)
            await session.commit()
        logger.info("User %s disconnected Confluence", user_id)

    async def list_spaces(self, user_id: UUID) -> list[SpaceChoice]:
        spaces = await self._fetch_spaces(user_id)
        async with self._session_factory() as session:
            stored = await ConfluenceRepository(session).list_spaces(user_id)
        selected = {(space.site_id, space.space_id) for space in stored}
        return [
            SpaceChoice(space, (space.site_id, space.id) in selected)
            for space in spaces
        ]

    async def select_spaces(self, user_id: UUID, refs: Collection[SpaceRef]) -> None:
        """Заменить выбор. Раздел должен быть виден пользователю в Confluence."""
        available = {
            (space.site_id, space.id): space
            for space in await self._fetch_spaces(user_id)
        }
        wanted = set(refs)
        if not wanted <= available.keys():
            raise UnknownSpaceError
        async with self._session_factory() as session:
            repository = ConfluenceRepository(session)
            # Блокировка: два сохранения подряд не перемешают выбор.
            if await repository.get(user_id, for_update=True) is None:
                raise ReconnectRequiredError
            stored = {
                (space.site_id, space.space_id): space
                for space in await repository.list_spaces(user_id)
            }
            await repository.remove_spaces(
                [space for ref, space in stored.items() if ref not in wanted]
            )
            await repository.add_spaces(
                [
                    ConfluenceSpace(
                        user_id=user_id,
                        site_id=site_id,
                        space_id=space_id,
                        key=available[site_id, space_id].key,
                        name=available[site_id, space_id].name,
                    )
                    for site_id, space_id in wanted - stored.keys()
                ]
            )
            await session.commit()
        logger.info("User %s selected %s spaces", user_id, len(wanted))

    async def request_sync(self, user_id: UUID) -> None:
        """Перечитать разделы, не дожидаясь расписания."""
        async with self._session_factory() as session:
            await ConfluenceRepository(session).request_sync(user_id)
            await session.commit()

    async def list_sync_states(self, user_id: UUID) -> Sequence[SpaceSync]:
        async with self._session_factory() as session:
            return await ConfluenceRepository(session).list_sync_states(user_id)

    async def _fetch_spaces(self, user_id: UUID) -> list[Space]:
        sites = await self.list_sites(user_id)
        token = await self._access.get_token(user_id)
        client = self._access.require_client()
        return [
            space
            for site in sites or []
            for space in await client.list_spaces(token, site)
        ]


def _sites(connection: ConfluenceConnection) -> list[Site]:
    return [Site.model_validate(site) for site in connection.sites]
