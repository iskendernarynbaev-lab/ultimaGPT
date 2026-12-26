"""Списки и удаление файлов и диалогов со страницы настроек."""

from collections.abc import Callable
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from fake_harness import FakeHarness, finished, text
from fake_storage import FakeStorage
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ultima_api.services.file_cleanup import FileCleanup

type Ask = Callable[..., str]


@pytest.fixture
def ask(client: TestClient, harness: FakeHarness) -> Ask:
    """Задать вопрос с файлами в новом или готовом диалоге, вернуть его id."""

    def send(*names: str, title: str = "Диалог", conversation: str = "") -> str:
        id_ = (
            conversation
            or client.post("/conversations", json={"title": title}).json()["id"]
        )
        harness.will_stream(text("Да"), finished())
        files = [{"name": name, "content": "план"} for name in names]
        question = {"content": "Что тут?", "model": "qwen", "attachments": files}
        response = client.post(f"/conversations/{id_}/messages", json=question)
        assert response.status_code == 200
        return id_

    return send


def _files(client: TestClient) -> list[dict[str, Any]]:
    return client.get("/attachments").json()


def _names(client: TestClient) -> list[str]:
    return [file["name"] for file in _files(client)]


def _retry_cleanup(client: TestClient) -> None:
    cleanup: FileCleanup = cast("FastAPI", client.app).state.file_cleanup
    assert client.portal is not None
    client.portal.call(cleanup.run_once)


def test_files_of_all_conversations_are_listed_newest_first(
    client: TestClient, ask: Ask
) -> None:
    ask("a.txt", title="Первый")
    second = ask("b.txt", "c.txt", title="Второй")

    files = _files(client)

    assert [file["name"] for file in files] == ["b.txt", "c.txt", "a.txt"]
    assert files[0]["conversation_id"] == second
    assert files[0]["conversation_title"] == "Второй"
    assert files[0]["size"] == len("план".encode())


def test_file_list_is_paginated(client: TestClient, ask: Ask) -> None:
    ask("a", "b", "c")

    page = client.get("/attachments", params={"limit": 1, "offset": 1}).json()

    assert [file["name"] for file in page] == ["b"]


def test_deleted_file_disappears_but_its_message_stays(
    client: TestClient, storage: FakeStorage, ask: Ask
) -> None:
    conversation = ask("a.txt", "b.txt")
    deleted = _files(client)[0]["id"]

    response = client.post("/attachments/delete", json={"ids": [deleted]})

    assert response.json() == {"deleted": 1}
    assert _names(client) == ["b.txt"]
    assert len(storage.names()) == 1
    assert client.get(f"/attachments/{deleted}").status_code == 404
    question = client.get(f"/conversations/{conversation}/messages").json()[0]
    assert [(f["name"], f["deleted"]) for f in question["attachments"]] == [
        ("a.txt", True),
        ("b.txt", False),
    ]


def test_agent_is_told_that_file_was_deleted(
    client: TestClient, harness: FakeHarness, ask: Ask
) -> None:
    conversation = ask("a.txt")
    client.delete("/attachments")

    ask(conversation=conversation)

    sent = harness.requests[-1].content.decode()
    assert "a.txt" in sent
    assert "user has deleted this file" in sent
    assert "план" not in sent


def test_deleting_everything_does_not_touch_other_users(
    client: TestClient, ask: Ask, authorize: Callable[[UUID], dict[str, str]]
) -> None:
    conversation = ask("a.txt")
    stranger = authorize(uuid4())
    file_ids = {"ids": [_files(client)[0]["id"]]}

    answers = [
        client.delete("/attachments", headers=stranger),
        client.delete("/conversations", headers=stranger),
        client.post("/attachments/delete", json=file_ids, headers=stranger),
        client.post(
            "/conversations/delete", json={"ids": [conversation]}, headers=stranger
        ),
    ]

    assert [answer.json() for answer in answers] == [{"deleted": 0}] * 4
    assert client.get("/attachments", headers=stranger).json() == []
    assert _names(client) == ["a.txt"]


def test_selected_conversations_are_deleted_with_their_files(
    client: TestClient, storage: FakeStorage, ask: Ask
) -> None:
    first, second = ask("a.txt"), ask("b.txt")
    ask("c.txt")

    response = client.post(
        "/conversations/delete", json={"ids": [first, second, str(uuid4())]}
    )

    assert response.json() == {"deleted": 2}
    assert _names(client) == ["c.txt"]
    assert len(storage.names()) == 1


def test_all_conversations_are_deleted_at_once(
    client: TestClient, storage: FakeStorage, ask: Ask
) -> None:
    ask("a.txt")
    ask("b.txt")

    assert client.delete("/conversations").json() == {"deleted": 2}

    assert client.get("/conversations").json() == []
    assert storage.names() == []


def test_usage_counts_only_available_files(client: TestClient, ask: Ask) -> None:
    ask("a.txt", "b.txt")
    client.post("/attachments/delete", json={"ids": [_files(client)[0]["id"]]})

    size = len("план".encode())
    assert client.get("/usage").json() == {
        "conversations": 1,
        "files": 1,
        "files_size": size,
    }
    assert client.get("/conversations").json()[0]["file_count"] == 1


def test_new_user_has_empty_usage(client: TestClient) -> None:
    empty = {"conversations": 0, "files": 0, "files_size": 0}

    assert client.get("/usage").json() == empty


@pytest.mark.parametrize("path", ["/attachments", "/conversations"])
def test_files_are_deleted_later_when_storage_is_down(
    client: TestClient, storage: FakeStorage, ask: Ask, path: str
) -> None:
    ask("a.txt")
    storage.broken = True

    assert client.delete(path).json() == {"deleted": 1}
    assert _names(client) == []
    storage.broken = False
    assert len(storage.names()) == 1

    _retry_cleanup(client)

    assert storage.names() == []


@pytest.mark.parametrize("path", ["/attachments", "/conversations"])
@pytest.mark.parametrize("ids", [[], ["not-a-uuid"], [str(uuid4())] * 1001])
def test_invalid_selection_is_rejected(
    client: TestClient, path: str, ids: list[str]
) -> None:
    assert client.post(f"{path}/delete", json={"ids": ids}).status_code == 422
