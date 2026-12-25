import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ultima_auth.exceptions import GoogleSignInError, InvalidTokenError
from ultima_auth.google import GoogleIdentity
from ultima_auth.models import Role

ALGORITHM = "EdDSA"
ISSUER = "ultima-auth"
AUDIENCE = "ultima"
# Другой получатель: этот токен не подойдёт вместо access-токена, и наоборот.
GOOGLE_LINK_AUDIENCE = "ultima-google-link"
GOOGLE_LINK_TTL = timedelta(minutes=10)


class AccessTokens:
    """Выпуск и проверка JWT. Другим сервисам для проверки хватит открытого ключа."""

    def __init__(self, private_key: Ed25519PrivateKey, ttl: timedelta) -> None:
        self._private_key = private_key
        self._public_key = private_key.public_key()
        self.ttl = ttl

    def issue(self, user_id: UUID, role: Role) -> str:
        now = datetime.now(UTC)
        claims = {
            "iss": ISSUER,
            "aud": AUDIENCE,
            "sub": str(user_id),
            "role": role.value,
            "iat": now,
            "exp": now + self.ttl,
        }
        return jwt.encode(claims, self._private_key, algorithm=ALGORITHM)

    def verify(self, token: str) -> UUID:
        """Вернуть id пользователя или бросить InvalidTokenError."""
        try:
            claims = jwt.decode(
                token,
                self._public_key,
                algorithms=[ALGORITHM],
                audience=AUDIENCE,
                issuer=ISSUER,
                options={"require": ["exp", "sub"]},
            )
            return UUID(claims["sub"])
        except (jwt.InvalidTokenError, ValueError) as error:
            raise InvalidTokenError from error


class GoogleLinkTokens:
    """Помнит проверенный аккаунт Google, пока пользователь вводит пароль."""

    def __init__(self, private_key: Ed25519PrivateKey) -> None:
        self._private_key = private_key
        self._public_key = private_key.public_key()

    def issue(self, identity: GoogleIdentity) -> str:
        claims = {
            "iss": ISSUER,
            "aud": GOOGLE_LINK_AUDIENCE,
            "sub": identity.subject,
            "email": identity.email,
            "exp": datetime.now(UTC) + GOOGLE_LINK_TTL,
        }
        return jwt.encode(claims, self._private_key, algorithm=ALGORITHM)

    def verify(self, token: str) -> GoogleIdentity:
        try:
            claims = jwt.decode(
                token,
                self._public_key,
                algorithms=[ALGORITHM],
                audience=GOOGLE_LINK_AUDIENCE,
                issuer=ISSUER,
                options={"require": ["exp", "sub", "email"]},
            )
        except jwt.InvalidTokenError as error:
            raise GoogleSignInError from error
        return GoogleIdentity(subject=claims["sub"], email=claims["email"])


def generate_refresh_token() -> str:
    return secrets.token_urlsafe(32)


def hash_refresh_token(token: str) -> str:
    # Токен случайный и длинный, перебор невозможен, поэтому хватает быстрого SHA-256.
    return hashlib.sha256(token.encode()).hexdigest()
