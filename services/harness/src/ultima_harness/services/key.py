import logging
from uuid import UUID

from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ultima_harness.exceptions import (
    KeyRejectedError,
    KeyRequiredError,
    ProviderUnavailableError,
    StoredKeyUnreadableError,
)
from ultima_harness.llm.errors import LanguageModelError, ModelAccessError
from ultima_harness.llm.factory import LanguageModelFactory
from ultima_harness.models import KeyProvider
from ultima_harness.repositories.provider_key import ProviderKeyRepository
from ultima_harness.security.encryption import Cipher, DecryptionError

logger = logging.getLogger(__name__)


class KeyService:
    """Ключи пользователей к провайдерам моделей.

    Сессия открывается только на время запроса к базе: пока ждём провайдера
    или идёт ответ модели, соединение не занято.
    """

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        cipher: Cipher,
        models: LanguageModelFactory,
    ) -> None:
        self._session_factory = session_factory
        self._cipher = cipher
        self._models = models

    async def save(
        self, user_id: UUID, provider: KeyProvider, api_key: SecretStr
    ) -> str:
        """Проверить ключ у провайдера и сохранить. Возвращает последние 4 символа."""
        try:
            await self._models.check_key(provider, api_key)
        except ModelAccessError as error:
            raise KeyRejectedError(provider) from error
        except LanguageModelError as error:
            logger.warning("Key check failed: %r", error.__cause__)
            raise ProviderUnavailableError(provider) from error

        key = api_key.get_secret_value()
        last_four = key[-4:]
        async with self._session_factory() as session:
            await ProviderKeyRepository(session).save(
                user_id,
                provider,
                encrypted_key=self._cipher.encrypt(key, _context(user_id, provider)),
                last_four=last_four,
            )
            await session.commit()
        logger.info("User %s saved %s key", user_id, provider)
        return last_four

    async def get(self, user_id: UUID, provider: KeyProvider) -> SecretStr:
        async with self._session_factory() as session:
            stored = await ProviderKeyRepository(session).get(user_id, provider)
        if stored is None:
            raise KeyRequiredError(provider)
        try:
            return SecretStr(
                self._cipher.decrypt(stored.encrypted_key, _context(user_id, provider))
            )
        except DecryptionError as error:
            logger.exception("%s key of user %s is unreadable", provider, user_id)
            raise StoredKeyUnreadableError(provider) from error

    async def list_last_four(self, user_id: UUID) -> dict[KeyProvider, str]:
        async with self._session_factory() as session:
            keys = await ProviderKeyRepository(session).list(user_id)
        return {key.provider: key.last_four for key in keys}

    async def delete(self, user_id: UUID, provider: KeyProvider) -> None:
        async with self._session_factory() as session:
            await ProviderKeyRepository(session).delete(user_id, provider)
            await session.commit()
        logger.info("User %s deleted %s key", user_id, provider)


def _context(user_id: UUID, provider: KeyProvider) -> str:
    return f"{user_id}:{provider}"
