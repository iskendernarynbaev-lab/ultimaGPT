import json
from collections.abc import Callable
from typing import Any
from uuid import UUID, uuid4

import pytest
from fake_harness import FakeHarness, finished, text
from fastapi.testclient import TestClient

LAWYER = {
    "name": "Юрист",
    "color": "mint",
    "instructions": "Указывай пункт договора",
    "model": "qwen",
    "search_documents": True,
    "files": "read",
}


def _create(client: TestClient, **changes: Any) -> dict[str, Any]:
    response = client.post("/agents", json={**LAWYER, **changes})
    assert response.status_code == 201
    return response.json()


def _start(client: TestClient, agent_id: str | None) -> dict[str, Any]:
    payload = {"title": "Тест", "agent_id": agent_id}
    response = client.post("/conversations", json=payload)
    assert response.status_code == 201
    return response.json()


def _ask(client: TestClient, conversation_id: str, model: str = "qwen") -> None:
    response = client.post(
        f"/conversations/{conversation_id}/messages",
        json={"content": "Привет", "model": model},
    )
    assert response.status_code == 200


def test_created_agent_is_listed(client: TestClient) -> None:
    created = _create(client)

    assert {key: created[key] for key in LAWYER} == LAWYER
    assert client.get("/agents").json() == [created]


def test_agents_are_listed_in_order_of_creation(client: TestClient) -> None:
    for name in ("Юрист", "Редактор"):
        _create(client, name=name)

    assert [item["name"] for item in client.get("/agents").json()] == [
        "Юрист",
        "Редактор",
    ]


@pytest.mark.parametrize(
    "changes",
    [
        {"name": "  "},
        {"name": "x" * 41},
        {"name": "a\nb"},
        {"color": "#ff0000"},
        {"instructions": "x" * 4001},
        {"instructions": "a\0b"},
        {"model": "Bad Model"},
        {"files": "delete"},
    ],
)
def test_invalid_agent_is_rejected(client: TestClient, changes: dict[str, str]) -> None:
    response = client.post("/agents", json={**LAWYER, **changes})

    assert response.status_code == 422


def test_agent_can_be_changed(client: TestClient) -> None:
    agent = _create(client)
    changed = {**LAWYER, "name": "Кадровик", "search_documents": False}
    changed["files"] = "write"

    response = client.put(f"/agents/{agent['id']}", json=changed)

    assert response.status_code == 200
    assert response.json() == {**agent, **changed}
    assert client.get("/agents").json() == [response.json()]


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
def test_foreign_agent_looks_missing(
    client: TestClient, authorize: Callable[[UUID], dict[str, str]], method: str
) -> None:
    agent = _create(client)
    stranger = authorize(uuid4())

    response = client.request(
        method, f"/agents/{agent['id']}", json=LAWYER, headers=stranger
    )

    assert response.status_code == 404
    assert client.get("/agents", headers=stranger).json() == []
    assert client.get("/agents").json() == [agent]


def test_conversation_with_foreign_agent_is_not_created(
    client: TestClient, authorize: Callable[[UUID], dict[str, str]]
) -> None:
    agent = _create(client)
    stranger = authorize(uuid4())

    response = client.post(
        "/conversations",
        json={"title": "Тест", "agent_id": agent["id"]},
        headers=stranger,
    )

    assert response.status_code == 404
    assert client.get("/conversations", headers=stranger).json() == []


def test_agent_answers_with_its_own_model_and_settings(
    client: TestClient, harness: FakeHarness
) -> None:
    harness.will_stream(text("Да"), finished())
    agent = _create(client, model="claude")
    conversation = _start(client, agent["id"])
    assert conversation["agent_id"] == agent["id"]

    _ask(client, conversation["id"], model="qwen")

    sent = json.loads(harness.requests[-1].content)
    assert sent["model"] == "claude"
    assert sent["agent"] == {
        "name": "Юрист",
        "instructions": "Указывай пункт договора",
        "search_documents": True,
        "files": "read",
    }
    answer = client.get(f"/conversations/{conversation['id']}/messages").json()[-1]
    assert answer["model"] == "claude"


def test_changed_agent_is_used_in_existing_conversation(
    client: TestClient, harness: FakeHarness
) -> None:
    harness.will_stream(text("Да"), finished())
    agent = _create(client)
    conversation = _start(client, agent["id"])
    client.put(f"/agents/{agent['id']}", json={**LAWYER, "name": "Кадровик"})

    _ask(client, conversation["id"])

    assert json.loads(harness.requests[-1].content)["agent"]["name"] == "Кадровик"


def test_conversation_outlives_its_agent(
    client: TestClient, harness: FakeHarness
) -> None:
    harness.will_stream(text("Да"), finished())
    agent = _create(client)
    conversation = _start(client, agent["id"])

    assert client.delete(f"/agents/{agent['id']}").status_code == 204
    _ask(client, conversation["id"])

    path = f"/conversations/{conversation['id']}"
    assert client.get(path).json()["agent_id"] is None
    assert json.loads(harness.requests[-1].content)["agent"] is None
