from typing import Any

from fastapi.testclient import TestClient

PASSWORD = "correct horse battery"  # noqa: S105 - тестовое значение


def register(client: TestClient, email: str = "user@example.com") -> dict[str, Any]:
    response = client.post(
        "/auth/register", json={"email": email, "password": PASSWORD}
    )
    assert response.status_code == 201, response.text
    return response.json()


def login(
    client: TestClient, email: str = "user@example.com", password: str = PASSWORD
) -> dict[str, Any]:
    response = client.post("/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()


def login_headers(
    client: TestClient, email: str = "user@example.com"
) -> dict[str, str]:
    return {"Authorization": f"Bearer {login(client, email)['access_token']}"}


def refresh_status(client: TestClient, refresh_token: str) -> int:
    response = client.post("/auth/refresh", json={"refresh_token": refresh_token})
    return response.status_code
