import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs

import httpx
import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from helpers import PASSWORD, login, refresh_status, register

from ultima_auth.dependencies import get_google_client
from ultima_auth.google import GoogleClient
from ultima_auth.main import create_app

CLIENT_ID = "test-client-id"
SIGN_IN = {
    "code": "code-from-google",
    "code_verifier": "v" * 43,
    "redirect_uri": "http://localhost:3000/auth/google",
}


class FakeGoogle:
    """Точка обмена кода Google: отвечает ID-токеном с заданными данными."""

    def __init__(self) -> None:
        self.claims: dict[str, Any] = {
            "iss": "https://accounts.google.com",
            "aud": CLIENT_ID,
            "sub": "google-1",
            "email": "User@example.com",
            "email_verified": True,
            "exp": datetime.now(UTC) + timedelta(hours=1),
        }
        self.failure: httpx.Response | None = None
        self.requests: list[dict[str, list[str]]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(parse_qs(request.content.decode()))
        if self.failure is not None:
            return self.failure
        id_token = jwt.encode(self.claims, "k" * 32, algorithm="HS256")
        return httpx.Response(200, json={"id_token": id_token})


@pytest.fixture
def google() -> FakeGoogle:
    return FakeGoogle()


@pytest.fixture
def client(migrated_database: None, google: FakeGoogle) -> Iterator[TestClient]:
    app: FastAPI = create_app()
    http = httpx.AsyncClient(transport=httpx.MockTransport(google))
    app.dependency_overrides[get_google_client] = lambda: GoogleClient(
        http,
        client_id=CLIENT_ID,
        client_secret="test-secret",  # noqa: S106 - тестовое значение
    )
    with TestClient(app) as test_client:
        yield test_client
    asyncio.run(http.aclose())


def profile(client: TestClient, tokens: dict[str, Any]) -> dict[str, Any]:
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    response = client.get("/users/me", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def test_first_google_sign_in_creates_user(client: TestClient) -> None:
    response = client.post("/auth/google", json=SIGN_IN)

    assert response.status_code == 200
    user = profile(client, response.json())
    assert user["email"] == "user@example.com"
    assert user["role"] == "user"
    assert refresh_status(client, response.json()["refresh_token"]) == 200


def test_code_is_exchanged_with_secret_and_verifier(
    client: TestClient, google: FakeGoogle
) -> None:
    client.post("/auth/google", json=SIGN_IN)

    assert google.requests == [
        {
            "grant_type": ["authorization_code"],
            "client_id": [CLIENT_ID],
            "client_secret": ["test-secret"],
            **{name: [value] for name, value in SIGN_IN.items()},
        }
    ]


def test_user_is_recognized_after_changing_email_in_google(
    client: TestClient, google: FakeGoogle
) -> None:
    first = client.post("/auth/google", json=SIGN_IN).json()
    google.claims["email"] = "renamed@example.com"

    second = client.post("/auth/google", json=SIGN_IN).json()

    assert profile(client, second)["id"] == profile(client, first)["id"]


def test_google_user_cannot_log_in_with_password(client: TestClient) -> None:
    client.post("/auth/google", json=SIGN_IN)

    response = client.post(
        "/auth/login", json={"email": "user@example.com", "password": PASSWORD}
    )

    assert response.status_code == 401


def test_existing_account_is_linked_only_with_its_password(client: TestClient) -> None:
    user = register(client)

    conflict = client.post("/auth/google", json=SIGN_IN)
    assert conflict.status_code == 409
    link = {"link_token": conflict.json()["link_token"]}
    wrong = client.post("/auth/google/link", json={**link, "password": "wrong"})
    assert wrong.status_code == 401
    assert client.post("/auth/google", json=SIGN_IN).status_code == 409

    linked = client.post("/auth/google/link", json={**link, "password": PASSWORD})

    assert linked.status_code == 200
    assert profile(client, linked.json())["id"] == user["id"]
    again = client.post("/auth/google", json=SIGN_IN)
    assert profile(client, again.json())["id"] == user["id"]
    login(client)


def test_link_token_and_access_token_are_not_interchangeable(
    client: TestClient,
) -> None:
    register(client)
    link_token = client.post("/auth/google", json=SIGN_IN).json()["link_token"]
    access_token = login(client)["access_token"]

    as_access = client.get(
        "/users/me", headers={"Authorization": f"Bearer {link_token}"}
    )
    as_link = client.post(
        "/auth/google/link", json={"link_token": access_token, "password": PASSWORD}
    )

    assert as_access.status_code == 401
    assert as_link.status_code == 400


def test_deactivated_user_cannot_sign_in_with_google(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    user = profile(client, client.post("/auth/google", json=SIGN_IN).json())
    client.delete(f"/users/{user['id']}", headers=admin_headers)

    assert client.post("/auth/google", json=SIGN_IN).status_code == 401


@pytest.mark.parametrize(
    "claims",
    [
        {"email_verified": False},
        {"aud": "another-application"},
        {"iss": "https://evil.example.com"},
        {"exp": datetime(2020, 1, 1, tzinfo=UTC)},
    ],
)
def test_untrusted_identity_is_rejected(
    client: TestClient, google: FakeGoogle, claims: dict[str, Any]
) -> None:
    google.claims |= claims

    assert client.post("/auth/google", json=SIGN_IN).status_code == 400


@pytest.mark.parametrize(
    ("failure", "status"),
    [
        (httpx.Response(400, json={"error": "invalid_grant"}), 400),
        (httpx.Response(401, json={"error": "invalid_client"}), 502),
        (httpx.Response(503, text="unavailable"), 502),
        (httpx.Response(200, text="not json"), 502),
    ],
)
def test_google_failures_are_reported(
    client: TestClient, google: FakeGoogle, failure: httpx.Response, status: int
) -> None:
    google.failure = failure

    assert client.post("/auth/google", json=SIGN_IN).status_code == status


@pytest.mark.usefixtures("migrated_database")
@pytest.mark.parametrize(
    ("client_id", "expected", "status"), [("", None, 404), ("my-id", "my-id", 422)]
)
def test_client_id_is_published_only_when_configured(
    monkeypatch: pytest.MonkeyPatch,
    client_id: str,
    expected: str | None,
    status: int,
) -> None:
    monkeypatch.setenv("GOOGLE_CLIENT_ID", client_id)
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", client_id and "secret")
    # С настройками запрос доходит до проверки полей, наружу тест не обращается.
    payload = {} if client_id else SIGN_IN
    with TestClient(create_app()) as client:
        assert client.get("/auth/google").json() == {"client_id": expected}
        assert client.post("/auth/google", json=payload).status_code == status


def test_partial_google_settings_are_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "my-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "")

    with (
        pytest.raises(ValueError, match="GOOGLE_CLIENT_SECRET"),
        TestClient(create_app()),
    ):
        pass
