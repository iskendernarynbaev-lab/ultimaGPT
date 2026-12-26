import re
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi.testclient import TestClient

PUBLIC_PATHS = {"/health"}


def _claims(**overrides: Any) -> dict[str, Any]:
    return {
        "iss": "ultima-auth",
        "aud": "ultima",
        "sub": str(uuid4()),
        "exp": datetime.now(UTC) + timedelta(minutes=5),
        **overrides,
    }


def _status(client: TestClient, token: str) -> int:
    headers = {"Authorization": f"Bearer {token}"}
    return client.get("/conversations", headers=headers).status_code


def test_every_endpoint_except_health_requires_token(
    anonymous_client: TestClient,
) -> None:
    """Проверяет все маршруты из схемы, поэтому поймает и забытый новый."""
    paths: dict[str, dict[str, Any]] = anonymous_client.get("/openapi.json").json()[
        "paths"
    ]
    open_endpoints = {
        path
        for path, methods in paths.items()
        for method in methods
        if anonymous_client.request(
            method.upper(), re.sub(r"\{\w+\}", str(uuid4()), path)
        ).status_code
        != 401
    }

    assert "/conversations" in paths
    assert open_endpoints == PUBLIC_PATHS


def test_unauthorized_response_describes_scheme(anonymous_client: TestClient) -> None:
    response = anonymous_client.get("/conversations")

    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_valid_token_is_accepted(
    anonymous_client: TestClient, signing_key: Ed25519PrivateKey
) -> None:
    token = jwt.encode(_claims(), signing_key, algorithm="EdDSA")

    assert _status(anonymous_client, token) == 200


@pytest.mark.parametrize(
    "overrides",
    [
        {"exp": datetime(2020, 1, 1, tzinfo=UTC)},
        {"iss": "someone-else"},
        {"aud": "another-app"},
        {"sub": "not-a-uuid"},
    ],
    ids=["expired", "issuer", "audience", "subject"],
)
def test_token_with_wrong_claims_is_rejected(
    anonymous_client: TestClient,
    signing_key: Ed25519PrivateKey,
    overrides: dict[str, Any],
) -> None:
    token = jwt.encode(_claims(**overrides), signing_key, algorithm="EdDSA")

    assert _status(anonymous_client, token) == 401


def test_token_signed_with_another_key_is_rejected(
    anonymous_client: TestClient,
) -> None:
    token = jwt.encode(_claims(), Ed25519PrivateKey.generate(), algorithm="EdDSA")

    assert _status(anonymous_client, token) == 401


def test_unsigned_token_is_rejected(anonymous_client: TestClient) -> None:
    token = jwt.encode(_claims(), key="", algorithm="none")

    assert _status(anonymous_client, token) == 401
