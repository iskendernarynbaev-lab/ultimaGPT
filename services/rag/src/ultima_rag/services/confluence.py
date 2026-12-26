import logging
from collections.abc import Collection
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ultima_rag.confluence import ConfluenceClient, Site, Space, Tokens
from ultima_rag.exceptions import (
    ConfluenceDisabledError,
    NoSitesError,
    ReconnectRequiredError,
    UnknownSpaceError,
)
from ultima_rag.models import ConfluenceConnection, ConfluenceSpace
from ultima_rag.repositories.confluence import ConfluenceRepository
from ultima_rag.security.encryption import Cipher, DecryptionError

logger = logging.getLogger(__name__)

# Токен, которому осталось меньше, может истечь посреди запроса.
EXPIRY_MARGIN = timedelta(minutes=1)

# Номер раздела уникален только внутри своего сайта.
type SpaceRef = tuple[str, str]


@dataclass(frozen=True, slots=True)
class SpaceChoice:
    space: Space
    selected: bool


class ConfluenceService:
    """Подключение пользователя к Confluence и выбор разделов.

    Пока ждём Atlassian, соединение с базой не занято. Исключение – обновление
    токена, см. _refresh.
    """

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        cipher: Cipher,
        client: ConfluenceClient | None,
    ) -> None:
        self._session_factory = session_factory
        self._cipher = cipher
        self._client = client

    @property
    def client_id(self) -> str | None:
        return self._client.client_id if self._client else None

    async def list_sites(self, user_id: UUID) -> list[Site] | None:
        """Подключённые сайты. None, если Confluence не подключён."""
        async with self._session_factory() as session:
            connection = await ConfluenceRepository(session).get(user_id)
        return _sites(connection) if connection else None

    async def connect(
        self, user_id: UUID, *, code: str, redirect_uri: str
    ) -> list[Site]:
        client = self._require_client()
        tokens = await client.exchange(code=code, redirect_uri=redirect_uri)
        sites = await client.list_sites(tokens.access)
        if not sites:
            raise NoSitesError
        async with self._session_factory() as session:
            repository = ConfluenceRepository(session)
            await repository.save(
                user_id,
                **self._encrypt(user_id, tokens),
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

    async def _fetch_spaces(self, user_id: UUID) -> list[Space]:
        client = self._require_client()
        async with self._session_factory() as session:
            connection = await ConfluenceRepository(session).get(user_id)
        if connection is None:
            raise ReconnectRequiredError
        if _is_fresh(connection):
            token = self._decrypt(user_id, connection.encrypted_access_token, "access")
        else:
            token = await self._refresh(client, user_id)
        return [
            space
            for site in _sites(connection)
            for space in await client.list_spaces(token, site)
        ]

    async def _refresh(self, client: ConfluenceClient, user_id: UUID) -> str:
        """Обновить токен под блокировкой: refresh-токен Atlassian одноразовый."""
        async with self._session_factory() as session:
            repository = ConfluenceRepository(session)
            connection = await repository.get(user_id, for_update=True)
            if connection is None:
                raise ReconnectRequiredError
            # Пока ждали блокировку, токен мог обновить другой запрос.
            if _is_fresh(connection):
                encrypted = connection.encrypted_access_token
                return self._decrypt(user_id, encrypted, "access")
            encrypted = connection.encrypted_refresh_token
            tokens = await client.refresh(self._decrypt(user_id, encrypted, "refresh"))
            for name, value in self._encrypt(user_id, tokens).items():
                setattr(connection, name, value)
            await session.commit()
        return tokens.access

    def _require_client(self) -> ConfluenceClient:
        if self._client is None:
            raise ConfluenceDisabledError
        return self._client

    def _encrypt(self, user_id: UUID, tokens: Tokens) -> dict[str, bytes | datetime]:
        return {
            "encrypted_access_token": self._cipher.encrypt(
                tokens.access, _context(user_id, "access")
            ),
            "encrypted_refresh_token": self._cipher.encrypt(
                tokens.refresh, _context(user_id, "refresh")
            ),
            "access_expires_at": tokens.expires_at,
        }

    def _decrypt(self, user_id: UUID, encrypted: bytes, kind: str) -> str:
        try:
            return self._cipher.decrypt(encrypted, _context(user_id, kind))
        except DecryptionError as error:
            # Мастер-ключ заменили. Для пользователя выход один: подключить заново.
            logger.exception("Confluence tokens of user %s are unreadable", user_id)
            raise ReconnectRequiredError from error


def _is_fresh(connection: ConfluenceConnection) -> bool:
    return connection.access_expires_at > datetime.now(UTC) + EXPIRY_MARGIN


def _sites(connection: ConfluenceConnection) -> list[Site]:
    return [Site.model_validate(site) for site in connection.sites]


def _context(user_id: UUID, kind: str) -> str:
    return f"{user_id}:confluence:{kind}"
