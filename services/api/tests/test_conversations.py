from collections.abc import Callable
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient


def _create(client: TestClient, title: str) -> str:
    response = client.post("/conversations", json={"title": title})
    assert response.status_code == 201
    return response.json()["id"]


def test_created_conversation_can_be_fetched(client: TestClient) -> None:
    conversation_id = _create(client, "Первый диалог")

    response = client.get(f"/conversations/{conversation_id}")

    assert response.status_code == 200
    assert response.json()["title"] == "Первый диалог"


def test_title_is_stripped(client: TestClient) -> None:
    response = client.post("/conversations", json={"title": "  RAG  "})

    assert response.json()["title"] == "RAG"


@pytest.mark.parametrize("title", ["", "   ", "x" * 201])
def test_invalid_title_is_rejected(client: TestClient, title: str) -> None:
    response = client.post("/conversations", json={"title": title})

    assert response.status_code == 422


def test_list_returns_newest_first(client: TestClient) -> None:
    for title in ("first", "second", "third"):
        _create(client, title)

    response = client.get("/conversations")

    assert [item["title"] for item in response.json()] == ["third", "second", "first"]


def test_list_is_paginated(client: TestClient) -> None:
    for title in ("first", "second", "third"):
        _create(client, title)

    response = client.get("/conversations", params={"limit": 1, "offset": 1})

    assert [item["title"] for item in response.json()] == ["second"]


def test_deleted_conversation_is_gone(client: TestClient) -> None:
    conversation_id = _create(client, "Удалить")

    response = client.delete(f"/conversations/{conversation_id}")

    assert response.status_code == 204
    assert client.get(f"/conversations/{conversation_id}").status_code == 404


@pytest.mark.parametrize("method", ["GET", "DELETE"])
def test_unknown_conversation_returns_404(client: TestClient, method: str) -> None:
    conversation_id = uuid4()

    response = client.request(method, f"/conversations/{conversation_id}")

    assert response.status_code == 404
    assert response.json() == {"detail": f"Conversation {conversation_id} not found"}


@pytest.mark.parametrize("method", ["GET", "DELETE"])
def test_foreign_conversation_looks_missing(
    client: TestClient, authorize: Callable[[UUID], dict[str, str]], method: str
) -> None:
    conversation_id = _create(client, "Личное")
    path = f"/conversations/{conversation_id}"

    response = client.request(method, path, headers=authorize(uuid4()))

    assert response.status_code == 404
    assert client.get(path).status_code == 200


def test_list_contains_only_own_conversations(
    client: TestClient, authorize: Callable[[UUID], dict[str, str]]
) -> None:
    _create(client, "Личное")

    response = client.get("/conversations", headers=authorize(uuid4()))

    assert response.json() == []
