from typing import Any

import pytest
from fake_providers import FakeProviders
from fastapi.testclient import TestClient

RUN = {"model": "qwen-local", "messages": [{"role": "user", "content": "Привет"}]}


def test_health_returns_ok(anonymous_client: TestClient) -> None:
    assert anonymous_client.get("/health").json() == {"status": "ok"}


def test_every_endpoint_except_health_requires_token(
    anonymous_client: TestClient, providers: FakeProviders
) -> None:
    paths: dict[str, dict[str, Any]] = anonymous_client.get("/openapi.json").json()[
        "paths"
    ]
    open_endpoints = {
        path
        for path, methods in paths.items()
        for method in methods
        if anonymous_client.request(
            method.upper(), path.replace("{provider}", "anthropic"), json=RUN
        ).status_code
        != 401
    }

    assert {"/runs", "/models", "/keys/{provider}"} <= paths.keys()
    assert open_endpoints == {"/health"}
    assert providers.local_requests == 0


def test_run_is_streamed_as_server_sent_events(
    client: TestClient, providers: FakeProviders
) -> None:
    response = client.post("/runs", json=RUN)

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    lines = response.text.splitlines()
    names = [line.removeprefix("event: ") for line in lines if line[:6] == "event:"]
    assert names == ["text_delta", "run_finished"]
    assert providers.local_requests == 1


def test_attached_files_are_accepted(
    client: TestClient, providers: FakeProviders
) -> None:
    attachment = {"name": "a.py", "content": "x" * 1024 * 1024}
    message = {"role": "user", "content": "Что тут?", "attachments": [attachment]}

    response = client.post("/runs", json={**RUN, "messages": [message]})

    assert response.status_code == 200
    assert providers.local_requests == 1


def test_unknown_model_is_rejected_before_stream(client: TestClient) -> None:
    response = client.post("/runs", json={**RUN, "model": "missing"})

    assert response.status_code == 422
    assert response.json()["code"] == "unknown_model"


@pytest.mark.parametrize(
    "messages",
    [
        [],
        [{"role": "user", "content": ""}],
        [{"role": "assistant", "content": "a"}],
        [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"}],
        [{"role": "system", "content": "a"}, {"role": "user", "content": "b"}],
    ],
    ids=["empty", "blank", "assistant-first", "assistant-last", "system-role"],
)
def test_invalid_history_is_rejected(
    client: TestClient, providers: FakeProviders, messages: list[dict[str, str]]
) -> None:
    response = client.post("/runs", json={**RUN, "messages": messages})

    assert response.status_code == 422
    assert providers.local_requests == 0
