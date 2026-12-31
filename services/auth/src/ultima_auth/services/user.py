import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from ultima_auth.exceptions import (
    IncorrectPasswordError,
    SelfAdminChangeError,
    UserNotFoundError,
)
from ultima_auth.models import Role, User
from ultima_auth.repositories.refresh_token import RefreshTokenRepository
from ultima_auth.repositories.user import UserRepository
from ultima_auth.security.passwords import PasswordHasher

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class UserChanges:
    """Изменения пользователя. None означает «не менять»."""

    email: str | None = None
    password: str | None = None
    role: Role | None = None
    is_active: bool | None = None


class UserService:
    """Управление пользователями."""

    def __init__(
        self,
        session: AsyncSession,
        users: UserRepository,
        refresh_tokens: RefreshTokenRepository,
        passwords: PasswordHasher,
    ) -> None:
        self._session = session
        self._users = users
        self._refresh_tokens = refresh_tokens
        self._passwords = passwords

    async def create(self, email: str, password: str, role: Role) -> User:
        user = User(
            email=email, password_hash=await self._passwords.hash(password), role=role
        )
        await self._users.save(user)
        await self._session.commit()
        logger.info("User %s created with role %s", user.id, user.role)
        return user

    async def get(self, user_id: UUID) -> User:
        user = await self._users.get(user_id)
        if user is None:
            raise UserNotFoundError(user_id)
        return user

    async def list_recent(
        self, *, role: Role | None, is_active: bool | None, limit: int, offset: int
    ) -> tuple[Sequence[User], int]:
        return await self._users.list_recent(
            role=role, is_active=is_active, limit=limit, offset=offset
        )

    async def update_own_profile(
        self,
        user: User,
        *,
        current_password: str,
        email: str | None,
        new_password: str | None,
    ) -> User:
        if not await self._passwords.verify(current_password, user.password_hash):
            raise IncorrectPasswordError
        return await self._apply(user, UserChanges(email=email, password=new_password))

    async def update_as_admin(
        self, admin: User, user_id: UUID, changes: UserChanges
    ) -> User:
        changes_own_access = changes.is_active is False or (
            changes.role is not None and changes.role != admin.role
        )
        if user_id == admin.id and changes_own_access:
            raise SelfAdminChangeError
        return await self._apply(await self.get(user_id), changes)

    async def grant_admin(self, email: str) -> bool:
        """Сделать пользователя администратором. False, если такого email нет."""
        user = await self._users.get_by_email(email)
        if user is None:
            return False
        await self._apply(user, UserChanges(role=Role.ADMIN))
        return True

    async def deactivate(self, admin: User, user_id: UUID) -> None:
        await self.update_as_admin(admin, user_id, UserChanges(is_active=False))

    async def _apply(self, user: User, changes: UserChanges) -> User:
        if changes.email is not None:
            user.email = changes.email
        if changes.password is not None:
            user.password_hash = await self._passwords.hash(changes.password)
        if changes.role is not None:
            user.role = changes.role
        if changes.is_active is not None:
            user.is_active = changes.is_active
        await self._users.save(user)

        if changes.password is not None or changes.is_active is False:
            await self._refresh_tokens.revoke_all_for_user(user.id, datetime.now(UTC))
        await self._session.commit()
        logger.info("User %s updated", user.id)
        return user
