import logging

from ultima_auth.exceptions import (
    EmailAlreadyExistsError,
    GoogleLinkRequiredError,
    InvalidCredentialsError,
)
from ultima_auth.google import GoogleClient, GoogleIdentity
from ultima_auth.models import Role, User
from ultima_auth.repositories.user import UserRepository
from ultima_auth.security.tokens import GoogleLinkTokens
from ultima_auth.services.auth import AuthService, TokenPair

logger = logging.getLogger(__name__)


class GoogleAuthService:
    """Вход через Google и подключение Google к аккаунту с паролем."""

    def __init__(
        self,
        *,
        auth: AuthService,
        users: UserRepository,
        link_tokens: GoogleLinkTokens,
    ) -> None:
        self._auth = auth
        self._users = users
        self._link_tokens = link_tokens

    async def login(
        self, google: GoogleClient, *, code: str, code_verifier: str, redirect_uri: str
    ) -> TokenPair:
        # До первого запроса к базе: пока ждём Google, соединение не занято.
        identity = await google.exchange(
            code=code, code_verifier=code_verifier, redirect_uri=redirect_uri
        )
        user = await self._users.get_by_google_subject(identity.subject)
        if user is None:
            user = await self._create(identity)
        if not user.is_active:
            logger.warning("Google login failed: user %s is inactive", user.id)
            raise InvalidCredentialsError
        return await self._auth.open_session(user)

    async def link(self, link_token: str, password: str) -> TokenPair:
        identity = self._link_tokens.verify(link_token)
        user = await self._auth.check_password(identity.email, password)
        user.google_subject = identity.subject
        await self._users.save(user)
        logger.info("Google account linked to user %s", user.id)
        return await self._auth.open_session(user)

    async def _create(self, identity: GoogleIdentity) -> User:
        user = User(
            email=identity.email, google_subject=identity.subject, role=Role.USER
        )
        try:
            await self._users.save(user)
        except EmailAlreadyExistsError as error:
            # Email при регистрации не подтверждается: аккаунт мог заранее завести
            # кто-то другой. Поэтому объединяем только после ввода пароля.
            raise GoogleLinkRequiredError(self._link_tokens.issue(identity)) from error
        logger.info("User %s created with Google", user.id)
        return user
