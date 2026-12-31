import asyncio
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from helpers import PASSWORD, login, login_headers, refresh_status, register

from ultima_auth.cli import grant_admin

NEW_PASSWORD = "another long password"  # noqa: S105 - тестовое значение

ADMIN_REQUESTS = [
    ("GET", "/users"),
    ("POST", "/users"),
    ("GET", f"/users/{uuid4()}"),
    ("PATCH", f"/users/{uuid4()}"),
    ("DELETE", f"/users/{uuid4()}"),
]


@pytest.mark.parametrize(("method", "path"), ADMIN_REQUESTS)
def test_admin_endpoints_require_token(
    client: TestClient, method: str, path: str
) -> None:
    assert client.request(method, path, json={}).status_code == 401


@pytest.mark.parametrize(("method", "path"), ADMIN_REQUESTS)
def test_admin_endpoints_are_forbidden_for_users(
    client: TestClient, method: str, path: str
) -> None:
    register(client)
    payload = {"email": "new@example.com", "password": PASSWORD}

    response = client.request(method, path, json=payload, headers=login_headers(client))

    assert response.status_code == 403


def test_admin_creates_and_reads_user(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    created = client.post(
        "/users",
        json={"email": "new@example.com", "password": PASSWORD, "role": "admin"},
        headers=admin_headers,
    )
    assert created.status_code == 201

    response = client.get(f"/users/{created.json()['id']}", headers=admin_headers)

    assert response.json() == created.json()
    assert response.json()["role"] == "admin"


def test_unknown_user_returns_404(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    response = client.get(f"/users/{uuid4()}", headers=admin_headers)

    assert response.status_code == 404


def test_list_is_paginated_newest_first(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    for name in ("first", "second", "third"):
        register(client, f"{name}@example.com")

    response = client.get(
        "/users", params={"limit": 2, "offset": 1}, headers=admin_headers
    )

    emails = [item["email"] for item in response.json()["items"]]
    assert emails == ["second@example.com", "first@example.com"]
    assert response.json()["total"] == 4


def test_list_is_filtered_by_role_and_status(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    register(client, "active@example.com")
    inactive = register(client, "inactive@example.com")
    client.delete(f"/users/{inactive['id']}", headers=admin_headers)

    response = client.get(
        "/users", params={"role": "user", "is_active": True}, headers=admin_headers
    )

    assert response.json()["total"] == 1
    assert response.json()["items"][0]["email"] == "active@example.com"


def test_admin_updates_only_given_fields(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    user = register(client)

    response = client.patch(
        f"/users/{user['id']}", json={"role": "admin"}, headers=admin_headers
    )

    assert response.status_code == 200
    assert response.json()["role"] == "admin"
    assert response.json()["email"] == user["email"]
    assert response.json()["updated_at"] > user["updated_at"]


def test_changing_email_to_taken_one_is_rejected(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    user = register(client)

    response = client.patch(
        f"/users/{user['id']}",
        json={"email": "admin@example.com"},
        headers=admin_headers,
    )

    assert response.status_code == 409


def test_deleted_user_loses_access_but_can_be_restored(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    user = register(client)
    tokens = login(client)
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    credentials = {"email": user["email"], "password": PASSWORD}

    response = client.delete(f"/users/{user['id']}", headers=admin_headers)

    assert response.status_code == 204
    assert client.get("/users/me", headers=headers).status_code == 401
    assert refresh_status(client, tokens["refresh_token"]) == 401
    assert client.post("/auth/login", json=credentials).status_code == 401

    client.patch(
        f"/users/{user['id']}", json={"is_active": True}, headers=admin_headers
    )
    assert client.post("/auth/login", json=credentials).status_code == 200


@pytest.mark.parametrize("payload", [{"role": "user"}, {"is_active": False}])
def test_admin_cannot_remove_own_access(
    client: TestClient, admin_headers: dict[str, str], payload: dict[str, object]
) -> None:
    admin_id = client.get("/users/me", headers=admin_headers).json()["id"]

    response = client.patch(f"/users/{admin_id}", json=payload, headers=admin_headers)

    assert response.status_code == 409


def test_user_changes_own_password(client: TestClient) -> None:
    register(client)
    old_session = login(client)

    response = client.patch(
        "/users/me",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        headers=login_headers(client),
    )

    assert response.status_code == 200
    assert refresh_status(client, old_session["refresh_token"]) == 401
    login(client, password=NEW_PASSWORD)


def test_profile_change_requires_current_password(client: TestClient) -> None:
    register(client)

    response = client.patch(
        "/users/me",
        json={"current_password": "wrong", "email": "new@example.com"},
        headers=login_headers(client),
    )

    assert response.status_code == 403


def test_user_cannot_change_own_role(client: TestClient) -> None:
    register(client)

    response = client.patch(
        "/users/me",
        json={"current_password": PASSWORD, "role": "admin"},
        headers=login_headers(client),
    )

    assert response.json()["role"] == "user"


def test_registered_user_can_be_made_admin_from_terminal(client: TestClient) -> None:
    email = register(client)["email"]
    assert client.get("/users", headers=login_headers(client)).status_code == 403

    assert asyncio.run(grant_admin(email.upper()))

    assert client.get("/users", headers=login_headers(client)).status_code == 200


def test_unknown_user_is_not_made_admin(client: TestClient) -> None:
    assert not asyncio.run(grant_admin("nobody@example.com"))
