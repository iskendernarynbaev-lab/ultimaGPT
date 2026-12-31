import json
from collections.abc import Callable
from typing import Any
from uuid import UUID, uuid4

import httpx2
import pytest
from fake_harness import FakeHarness, finished, text, tool_finished, tool_started
from fastapi.testclient import TestClient

UNAVAILABLE = {
    "type": "run_failed",
    "code": "unavailable",
    "message": "Assistant is unavailable, try again later",
}


@pytest.fixture
def path(client: TestClient, harness: FakeHarness) -> str:
    conversation = client.post("/conversations", json={"title": "Тест"}).json()
    return f"/conversations/{conversation['id']}/messages"


def _send(
    client: TestClient, path: str, content: str, model: str = "qwen"
) -> list[dict[str, Any]]:
    response = client.post(path, json={"content": content, "model": model})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    return [
        json.loads(line.removeprefix("data: "))
        for line in response.text.split("\n")
        if line.startswith("data: ")
    ]


def test_reply_is_streamed_and_saved(
    client: TestClient, harness: FakeHarness, path: str
) -> None:
    harness.will_stream(text("Здрав"), text("ствуй"), finished())

    started, *events = _send(client, path, "Привет")

    assert events == [text("Здрав"), text("ствуй"), finished()]
    question, answer = client.get(path).json()
    assert started == {
        "type": "reply_started",
        "user_message_id": question["id"],
        "message_id": answer["id"],
        "attachments": [],
    }
    assert (question["role"], question["content"]) == ("user", "Привет")
    assert (answer["role"], answer["content"]) == ("assistant", "Здравствуй")
    assert (answer["status"], answer["stop_reason"]) == ("completed", "end_turn")
    assert (answer["input_tokens"], answer["output_tokens"]) == (10, 5)


def test_harness_gets_whole_history_and_user_token(
    client: TestClient, harness: FakeHarness, path: str
) -> None:
    harness.will_stream(text("Приятно"), finished())
    harness.will_stream(text("Аня"), finished())

    _send(client, path, "Меня зовут Аня")
    _send(client, path, "Как меня зовут?")

    assert harness.sent_history() == [
        ("user", "Меня зовут Аня"),
        ("assistant", "Приятно"),
        ("user", "Как меня зовут?"),
    ]
    token = client.headers["Authorization"]
    assert harness.requests[-1].headers["Authorization"] == token


def test_model_is_chosen_for_each_question(
    client: TestClient, harness: FakeHarness, path: str
) -> None:
    harness.will_stream(text("Да"), finished())
    harness.will_stream(text("Да"), finished())

    _send(client, path, "Первый", "qwen")
    _send(client, path, "Второй", "claude")

    sent = [json.loads(request.content)["model"] for request in harness.requests]
    assert sent == ["qwen", "claude"]
    messages = client.get(path).json()
    assert [item["model"] for item in messages] == [None, "qwen", None, "claude"]


def test_refusal_of_harness_keeps_its_code(
    client: TestClient, harness: FakeHarness, path: str
) -> None:
    refusal = {"code": "key_required", "detail": "Model needs your key"}
    harness.will_respond(httpx2.Response(409, json=refusal))

    events = _send(client, path, "Привет")

    assert events[-1] == {
        "type": "run_failed",
        "code": "key_required",
        "message": "Model needs your key",
    }
    assert client.get(path).json()[-1]["status"] == "failed"


def test_history_contains_only_this_conversation(
    client: TestClient, harness: FakeHarness, path: str
) -> None:
    other = client.post("/conversations", json={"title": "Другой"}).json()
    harness.will_stream(text("Да"), finished())
    harness.will_stream(text("Да"), finished())

    _send(client, f"/conversations/{other['id']}/messages", "Секрет")
    _send(client, path, "Привет")

    assert harness.sent_history() == [("user", "Привет")]


def test_tool_calls_are_saved(
    client: TestClient, harness: FakeHarness, path: str
) -> None:
    harness.will_stream(
        text("Проверю."), tool_started(), tool_finished(), text("Полдень"), finished()
    )

    _send(client, path, "Который час?")

    answer = client.get(path).json()[-1]
    assert answer["content"] == "Проверю.\n\nПолдень"
    assert answer["tool_calls"] == [
        {
            "id": "call_1",
            "name": "clock",
            "input": {"timezone": "UTC"},
            "output": "12:00",
            "is_error": False,
            "preview": None,
        }
    ]


def test_symbols_unsupported_by_postgres_do_not_break_reply(
    client: TestClient, harness: FakeHarness, path: str
) -> None:
    harness.will_stream(
        tool_started(), tool_finished(output="a\0b"), text("a\0b\u2028c"), finished()
    )

    _send(client, path, "Привет")

    answer = client.get(path).json()[-1]
    assert answer["content"] == "ab\u2028c"
    assert answer["tool_calls"][0]["output"] == "ab"


@pytest.mark.parametrize(
    "response",
    [
        httpx2.ConnectError("secret detail"),
        httpx2.Response(500, text="secret detail"),
        httpx2.Response(401, json={"detail": "secret detail"}),
        httpx2.Response(
            200,
            headers={"content-type": "text/event-stream"},
            text='data: {"type": "secret detail"}\n\n',
        ),
    ],
    ids=["unreachable", "error", "unauthorized", "unknown-event"],
)
def test_harness_failure_becomes_event(
    client: TestClient,
    harness: FakeHarness,
    path: str,
    response: httpx2.Response | Exception,
) -> None:
    harness.will_respond(response)

    events = _send(client, path, "Привет")

    assert events[1:] == [UNAVAILABLE]
    assert client.get(path).json()[-1]["status"] == "failed"


def test_partial_answer_survives_broken_stream(
    client: TestClient, harness: FakeHarness, path: str
) -> None:
    harness.will_stream(text("Нача"))

    events = _send(client, path, "Привет")

    assert events[1:] == [text("Нача"), UNAVAILABLE]
    answer = client.get(path).json()[-1]
    assert (answer["status"], answer["content"]) == ("failed", "Нача")


def test_conversation_continues_after_failed_reply(
    client: TestClient, harness: FakeHarness, path: str
) -> None:
    failure = {
        "type": "run_failed",
        "code": "model_request",
        "message": "Model rejected the request",
    }
    harness.will_stream(failure)
    harness.will_stream(text("Да"), finished())

    assert _send(client, path, "Первый")[-1] == failure
    _send(client, path, "Второй")

    # Пустой ответ в историю не попадает: модели его не принимают.
    assert harness.sent_history() == [("user", "Первый"), ("user", "Второй")]


def test_messages_are_paginated_from_the_end(
    client: TestClient, harness: FakeHarness, path: str
) -> None:
    for number in ("1", "2"):
        harness.will_stream(text(f"Ответ {number}"), finished())
        _send(client, path, f"Вопрос {number}")

    latest = client.get(path, params={"limit": 3}).json()
    earlier = client.get(path, params={"before": latest[0]["position"]}).json()

    assert [item["content"] for item in latest] == ["Ответ 1", "Вопрос 2", "Ответ 2"]
    assert [item["content"] for item in earlier] == ["Вопрос 1"]


@pytest.mark.parametrize("content", ["", " \n", "a\0b", "x" * 100_001])
def test_invalid_content_is_rejected(
    client: TestClient, harness: FakeHarness, path: str, content: str
) -> None:
    response = client.post(path, json={"content": content, "model": "qwen"})

    assert response.status_code == 422
    assert client.get(path).json() == []


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_foreign_conversation_looks_missing(
    client: TestClient,
    harness: FakeHarness,
    path: str,
    authorize: Callable[[UUID], dict[str, str]],
    method: str,
) -> None:
    response = client.request(
        method,
        path,
        json={"content": "Привет", "model": "qwen"},
        headers=authorize(uuid4()),
    )

    assert response.status_code == 404
    assert harness.requests == []
    assert client.get(path).json() == []


def test_conversation_with_messages_can_be_deleted(
    client: TestClient, harness: FakeHarness, path: str
) -> None:
    harness.will_stream(text("Да"), finished())
    _send(client, path, "Привет")

    response = client.delete(path.removesuffix("/messages"))

    assert response.status_code == 204
    assert client.get(path).status_code == 404


@pytest.mark.parametrize("model", ["", "x" * 51, "../qwen"])
def test_malformed_model_is_rejected(
    client: TestClient, harness: FakeHarness, path: str, model: str
) -> None:
    response = client.post(path, json={"content": "Привет", "model": model})

    assert response.status_code == 422
    assert harness.requests == []
