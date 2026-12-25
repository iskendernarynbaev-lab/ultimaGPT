from collections.abc import Sequence
from uuid import UUID

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ultima_auth.exceptions import EmailAlreadyExistsError
from ultima_auth.models import Role, User

EMAIL_CONSTRAINT = "uq_users_email"


class UserRepository:
    """Запросы к таблице пользователей. Транзакцией управляет сервис."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, user: User) -> None:
        """Записать нового или изменённого пользователя.

        Уникальность email проверяет сама база: проверка запросом заранее
        пропустила бы две одновременные регистрации.
        """
        self._session.add(user)
        try:
            await self._session.flush()
        except IntegrityError as error:
            if EMAIL_CONSTRAINT in str(error.orig):
                raise EmailAlreadyExistsError from error
            raise

    async def get(self, user_id: UUID) -> User | None:
        return await self._session.get(User, user_id)

    async def get_by_email(self, email: str) -> User | None:
        return await self._session.scalar(select(User).where(User.email == email))

    async def get_by_google_subject(self, subject: str) -> User | None:
        return await self._session.scalar(
            select(User).where(User.google_subject == subject)
        )

    async def list_recent(
        self, *, role: Role | None, is_active: bool | None, limit: int, offset: int
    ) -> tuple[Sequence[User], int]:
        """Вернуть страницу и общее число подходящих пользователей."""
        filters: list[ColumnElement[bool]] = []
        if role is not None:
            filters.append(User.role == role)
        if is_active is not None:
            filters.append(User.is_active.is_(is_active))

        total = await self._session.scalar(
            select(func.count()).select_from(User).where(*filters)
        )
        page = await self._session.scalars(
            select(User)
            .where(*filters)
            .order_by(User.created_at.desc(), User.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return page.all(), total or 0
