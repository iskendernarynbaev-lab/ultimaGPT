from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from helpers import PASSWORD, login, login_headers, refresh_status, register

from ultima_auth.main import create_app


def test_registered_user_has_user_role_and_no_password_in_response(
    client: TestClient,
) -> None:
    user = register(client)

    assert user["role"] == "user"
    assert user["is_active"] is True
    assert not any("password" in field for field in user)


def test_register_ignores_requested_role(client: TestClient) -> None:
    response = client.post(
        "/auth/register",
        json={"email": "user@example.com", "password": PASSWORD, "role": "admin"},
    )

    assert response.json()["role"] == "user"


def test_email_is_unique_regardless_of_case(client: TestClient) -> None:
    register(client, "user@example.com")

    response = client.post(
        "/auth/register", json={"email": "USER@example.com", "password": PASSWORD}
    )

    assert response.status_code == 409


def test_concurrent_registration_creates_one_user(client: TestClient) -> None:
    def attempt(_: int) -> int:
        payload = {"email": "race@example.com", "password": PASSWORD}
        return client.post("/auth/register", json=payload).status_code

    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = sorted(pool.map(attempt, range(4)))

    assert statuses == [201, 409, 409, 409]


def test_validation_error_does_not_echo_password(client: TestClient) -> None:
    response = client.post("/auth/register", json={"password": "my-secret"})

    assert response.status_code == 422
    assert "my-secret" not in response.text


def test_short_password_is_rejected(client: TestClient) -> None:
    response = client.post(
        "/auth/register", json={"email": "user@example.com", "password": "short"}
    )

    assert response.status_code == 422


def test_login_gives_access_to_own_profile(client: TestClient) -> None:
    register(client)

    response = client.get("/users/me", headers=login_headers(client))

    assert response.status_code == 200
    assert response.json()["email"] == "user@example.com"


def test_login_failures_are_indistinguishable(client: TestClient) -> None:
    register(client)

    wrong_password = client.post(
        "/auth/login", json={"email": "user@example.com", "password": "wrong"}
    )
    unknown_email = client.post(
        "/auth/login", json={"email": "nobody@example.com", "password": "wrong"}
    )

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json()


def test_refresh_returns_working_tokens(client: TestClient) -> None:
    register(client)
    old = login(client)

    response = client.post(
        "/auth/refresh", json={"refresh_token": old["refresh_token"]}
    )

    assert response.status_code == 200
    new = response.json()
    headers = {"Authorization": f"Bearer {new['access_token']}"}
    assert client.get("/users/me", headers=headers).status_code == 200
    assert refresh_status(client, new["refresh_token"]) == 200


def test_reused_refresh_token_revokes_whole_session(client: TestClient) -> None:
    register(client)
    stolen = login(client)["refresh_token"]
    current = client.post("/auth/refresh", json={"refresh_token": stolen}).json()

    assert refresh_status(client, stolen) == 401
    assert refresh_status(client, current["refresh_token"]) == 401


def test_logout_revokes_only_current_session(client: TestClient) -> None:
    register(client)
    laptop, phone = login(client), login(client)

    response = client.post(
        "/auth/logout", json={"refresh_token": laptop["refresh_token"]}
    )

    assert response.status_code == 204
    assert refresh_status(client, laptop["refresh_token"]) == 401
    assert refresh_status(client, phone["refresh_token"]) == 200


def test_unknown_refresh_token_is_rejected(client: TestClient) -> None:
    assert refresh_status(client, "unknown") == 401


@pytest.mark.usefixtures("migrated_database")
def test_expired_tokens_are_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AUTH_ACCESS_TOKEN_TTL", "PT0S")
    monkeypatch.setenv("AUTH_REFRESH_TOKEN_TTL", "PT0S")
    with TestClient(create_app()) as client:
        register(client)
        tokens = login(client)
        headers = {"Authorization": f"Bearer {tokens['access_token']}"}

        assert client.get("/users/me", headers=headers).status_code == 401
        assert refresh_status(client, tokens["refresh_token"]) == 401
