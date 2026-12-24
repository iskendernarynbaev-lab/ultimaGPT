from datetime import timedelta
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ultima_auth.exceptions import InvalidTokenError
from ultima_auth.models import Role
from ultima_auth.security.tokens import AccessTokens

TTL = timedelta(minutes=15)


def test_issued_token_is_verified() -> None:
    tokens = AccessTokens(Ed25519PrivateKey.generate(), TTL)
    user_id = uuid4()

    assert tokens.verify(tokens.issue(user_id, Role.USER)) == user_id


def test_token_signed_with_another_key_is_rejected() -> None:
    tokens = AccessTokens(Ed25519PrivateKey.generate(), TTL)
    foreign = AccessTokens(Ed25519PrivateKey.generate(), TTL)

    with pytest.raises(InvalidTokenError):
        tokens.verify(foreign.issue(uuid4(), Role.ADMIN))


def test_unsigned_token_is_rejected() -> None:
    tokens = AccessTokens(Ed25519PrivateKey.generate(), TTL)
    claims = jwt.decode(
        tokens.issue(uuid4(), Role.ADMIN), options={"verify_signature": False}
    )

    with pytest.raises(InvalidTokenError):
        tokens.verify(jwt.encode(claims, key="", algorithm="none"))
