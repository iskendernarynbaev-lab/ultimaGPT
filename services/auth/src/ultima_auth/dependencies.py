from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ultima_auth.exceptions import (
    GoogleSignInDisabledError,
    InvalidTokenError,
    PermissionDeniedError,
)
from ultima_auth.google import GoogleClient
from ultima_auth.models import Role, User
from ultima_auth.repositories.refresh_token import RefreshTokenRepository
from ultima_auth.repositories.user import UserRepository
from ultima_auth.security.passwords import PasswordHasher
from ultima_auth.security.tokens import AccessTokens, GoogleLinkTokens
from ultima_auth.services.auth import AuthService
from ultima_auth.services.google import GoogleAuthService
from ultima_auth.services.user import UserService


@dataclass(frozen=True, slots=True)
class Resources:
    """Общие объекты приложения, создаются один раз при старте."""

    session_factory: async_sessionmaker[AsyncSession]
    passwords: PasswordHasher
    access_tokens: AccessTokens
    refresh_token_ttl: timedelta
    google_link_tokens: GoogleLinkTokens
    google: GoogleClient | None


def get_resources(request: Request) -> Resources:
    return request.app.state.resources


ResourcesDep = Annotated[Resources, Depends(get_resources)]


async def get_session(resources: ResourcesDep) -> AsyncIterator[AsyncSession]:
    # Незакоммиченные изменения откатятся при выходе из блока.
    async with resources.session_factory() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_auth_service(session: SessionDep, resources: ResourcesDep) -> AuthService:
    return AuthService(
        session=session,
        users=UserRepository(session),
        refresh_tokens=RefreshTokenRepository(session),
        passwords=resources.passwords,
        access_tokens=resources.access_tokens,
        refresh_token_ttl=resources.refresh_token_ttl,
    )


def get_user_service(session: SessionDep, resources: ResourcesDep) -> UserService:
    return UserService(
        session=session,
        users=UserRepository(session),
        refresh_tokens=RefreshTokenRepository(session),
        passwords=resources.passwords,
    )


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


def get_google_auth_service(
    session: SessionDep, resources: ResourcesDep, auth: AuthServiceDep
) -> GoogleAuthService:
    return GoogleAuthService(
        auth=auth,
        users=UserRepository(session),
        link_tokens=resources.google_link_tokens,
    )


def get_google_client(resources: ResourcesDep) -> GoogleClient:
    if resources.google is None:
        raise GoogleSignInDisabledError
    return resources.google


GoogleAuthServiceDep = Annotated[GoogleAuthService, Depends(get_google_auth_service)]
GoogleClientDep = Annotated[GoogleClient, Depends(get_google_client)]
UserServiceDep = Annotated[UserService, Depends(get_user_service)]

# auto_error=False: ответ об ошибке формируем сами, одинаково для всех случаев.
bearer = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    service: AuthServiceDep,
) -> User:
    if credentials is None:
        raise InvalidTokenError
    return await service.authenticate(credentials.credentials)


CurrentUserDep = Annotated[User, Depends(get_current_user)]


def get_current_admin(user: CurrentUserDep) -> User:
    if user.role is not Role.ADMIN:
        raise PermissionDeniedError
    return user


CurrentAdminDep = Annotated[User, Depends(get_current_admin)]
