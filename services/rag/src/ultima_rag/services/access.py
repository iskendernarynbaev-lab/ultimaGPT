import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ultima_rag.confluence import ConfluenceClient, Tokens
from ultima_rag.exceptions import ConfluenceDisabledError, ReconnectRequiredError
from ultima_rag.models import ConfluenceConnection
from ultima_rag.repositories.confluence import ConfluenceRepository
from ultima_rag.security.encryption import Cipher, DecryptionError

logger = logging.getLogger(__name__)

# Токен, которому осталось меньше, может истечь посреди запроса.
EXPIRY_MARGIN = timedelta(minutes=1)


class ConfluenceAccess:
    """Действующий токен пользователя. Общий для API и фоновой загрузки."""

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

    async def get_token(self, user_id: UUID) -> str:
        self.require_client()
        async with self._session_factory() as session:
            connection = await ConfluenceRepository(session).get(user_id)
        if connection is None:
            raise ReconnectRequiredError
        if _is_fresh(connection):
            return self._decrypt(user_id, connection.encrypted_access_token, "access")
        return await self._refresh(user_id)

    async def _refresh(self, user_id: UUID) -> str:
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
            tokens = await self.require_client().refresh(
                self._decrypt(user_id, encrypted, "refresh")
            )
            for name, value in self.encrypt(user_id, tokens).items():
                setattr(connection, name, value)
            await session.commit()
        return tokens.access

    def require_client(self) -> ConfluenceClient:
        if self._client is None:
            raise ConfluenceDisabledError
        return self._client

    def encrypt(self, user_id: UUID, tokens: Tokens) -> dict[str, bytes | datetime]:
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


def _context(user_id: UUID, kind: str) -> str:
    return f"{user_id}:confluence:{kind}"
