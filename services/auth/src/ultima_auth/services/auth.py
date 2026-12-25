import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from ultima_auth.exceptions import InvalidCredentialsError, InvalidTokenError
from ultima_auth.models import RefreshToken, User
from ultima_auth.repositories.refresh_token import RefreshTokenRepository
from ultima_auth.repositories.user import UserRepository
from ultima_auth.security.passwords import PasswordHasher
from ultima_auth.security.tokens import (
    AccessTokens,
    generate_refresh_token,
    hash_refresh_token,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class TokenPair:
    access_token: str
    refresh_token: str
    expires_in: timedelta


class AuthService:
    """Вход, обновление токенов и выход."""

    def __init__(  # noqa: PLR0913 - зависимости передаются только по имени
        self,
        *,
        session: AsyncSession,
        users: UserRepository,
        refresh_tokens: RefreshTokenRepository,
        passwords: PasswordHasher,
        access_tokens: AccessTokens,
        refresh_token_ttl: timedelta,
    ) -> None:
        self._session = session
        self._users = users
        self._refresh_tokens = refresh_tokens
        self._passwords = passwords
        self._access_tokens = access_tokens
        self._refresh_token_ttl = refresh_token_ttl

    async def login(self, email: str, password: str) -> TokenPair:
        return await self.open_session(await self.check_password(email, password))

    async def check_password(self, email: str, password: str) -> User:
        """Вернуть активного пользователя или бросить InvalidCredentialsError."""
        user = await self._users.get_by_email(email)
        password_matches = await self._passwords.verify(
            password, user.password_hash if user else None
        )
        if user is None or not password_matches or not user.is_active:
            logger.warning("Login failed")
            raise InvalidCredentialsError
        return user

    async def open_session(self, user: User) -> TokenPair:
        """Начать новую сессию проверенного пользователя и завершить транзакцию."""
        await self._refresh_tokens.delete_expired_for_user(user.id, datetime.now(UTC))
        tokens = await self._issue_tokens(user, session_id=uuid4())
        await self._session.commit()
        logger.info("User %s logged in", user.id)
        return tokens

    async def refresh(self, refresh_token: str) -> TokenPair:
        now = datetime.now(UTC)
        stored = await self._refresh_tokens.get_for_update(
            hash_refresh_token(refresh_token)
        )
        if stored is None or stored.expires_at <= now:
            raise InvalidTokenError

        if stored.revoked_at is not None:
            # Токен уже обменяли: возможно, его украли. Закрываем всю сессию.
            await self._refresh_tokens.revoke_session(stored.session_id, now)
            await self._session.commit()
            logger.warning("Revoked refresh token reused, user %s", stored.user_id)
            raise InvalidTokenError

        user = await self._users.get(stored.user_id)
        if user is None or not user.is_active:
            raise InvalidTokenError

        stored.revoked_at = now
        tokens = await self._issue_tokens(user, session_id=stored.session_id)
        await self._session.commit()
        return tokens

    async def logout(self, refresh_token: str) -> None:
        stored = await self._refresh_tokens.get_for_update(
            hash_refresh_token(refresh_token)
        )
        if stored is None:
            return
        await self._refresh_tokens.revoke_session(stored.session_id, datetime.now(UTC))
        await self._session.commit()
        logger.info("User %s logged out", stored.user_id)

    async def authenticate(self, access_token: str) -> User:
        """Найти активного пользователя по access-токену."""
        user = await self._users.get(self._access_tokens.verify(access_token))
        if user is None or not user.is_active:
            raise InvalidTokenError
        return user

    async def _issue_tokens(self, user: User, session_id: UUID) -> TokenPair:
        refresh_token = generate_refresh_token()
        await self._refresh_tokens.add(
            RefreshToken(
                user_id=user.id,
                session_id=session_id,
                token_hash=hash_refresh_token(refresh_token),
                expires_at=datetime.now(UTC) + self._refresh_token_ttl,
            )
        )
        return TokenPair(
            access_token=self._access_tokens.issue(user.id, user.role),
            refresh_token=refresh_token,
            expires_in=self._access_tokens.ttl,
        )
