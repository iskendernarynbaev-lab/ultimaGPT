from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

import jwt
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import load_pem_public_key

from ultima_harness.exceptions import InvalidTokenError

# Договорённость с сервисом auth: он выпускает токены с этими значениями.
ALGORITHM = "EdDSA"
ISSUER = "ultima-auth"
AUDIENCE = "ultima"


@dataclass(frozen=True, slots=True)
class CurrentUser:
    id: UUID
    is_admin: bool


class AccessTokenVerifier:
    """Проверяет токены открытым ключом, не обращаясь к сервису auth."""

    def __init__(self, public_key: Ed25519PublicKey) -> None:
        self._public_key = public_key

    def verify(self, token: str) -> CurrentUser:
        """Вернуть пользователя или бросить InvalidTokenError."""
        try:
            claims = jwt.decode(
                token,
                self._public_key,
                algorithms=[ALGORITHM],
                audience=AUDIENCE,
                issuer=ISSUER,
                options={"require": ["exp", "sub"]},
            )
            return CurrentUser(UUID(claims["sub"]), claims.get("role") == "admin")
        except (jwt.InvalidTokenError, ValueError) as error:
            raise InvalidTokenError from error


def load_public_key(path: Path) -> Ed25519PublicKey:
    if not path.is_file():
        raise FileNotFoundError(f"JWT key {path} not found. Create it: make setup")
    key = load_pem_public_key(path.read_bytes())
    if not isinstance(key, Ed25519PublicKey):
        raise TypeError(f"Expected Ed25519 key in {path}, got {type(key).__name__}")
    return key
