import asyncio

import argon2
from argon2.exceptions import VerifyMismatchError


class PasswordHasher:
    """Argon2id. Намеренно медленный, поэтому работает в отдельном потоке."""

    def __init__(self) -> None:
        self._hasher = argon2.PasswordHasher()
        self._dummy_hash = self._hasher.hash("password of a non-existent user")

    async def hash(self, password: str) -> str:
        return await asyncio.to_thread(self._hasher.hash, password)

    async def verify(self, password: str, password_hash: str | None) -> bool:
        """Для несуществующего пользователя передать None.

        Проверка займёт столько же времени, и по нему нельзя будет понять,
        зарегистрирован ли email.
        """
        matches = await asyncio.to_thread(
            self._matches, password, password_hash or self._dummy_hash
        )
        return matches and password_hash is not None

    def _matches(self, password: str, password_hash: str) -> bool:
        try:
            return self._hasher.verify(password_hash, password)
        except VerifyMismatchError:
            return False
