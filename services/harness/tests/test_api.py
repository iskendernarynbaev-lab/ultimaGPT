from pathlib import Path
from typing import Any, cast
from uuid import uuid4

import pytest
from conftest import Authorize
from fake_providers import FakeProviders
from fastapi import FastAPI
from fastapi.testclient import TestClient

RUN = {"model": "qwen-local", "messages": [{"role": "user", "content": "Привет"}]}


def test_health_returns_ok(anonymous_client: TestClient) -> None:
    assert anonymous_client.get("/health").json() == {"status": "ok"}


def _fill(path: str) -> str:
    path = path.replace("{provider}", "anthropic")
    return path.replace("{approval_id}", str(uuid4()))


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
        if anonymous_client.request(method.upper(), _fill(path), json=RUN).status_code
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


@pytest.mark.parametrize(
    ("agent", "tools"),
    [
        (None, ["get_current_time", "search_documents"]),
        (
            {"name": "Юрист", "search_documents": True},
            ["get_current_time", "search_documents"],
        ),
        ({"name": "Юрист", "search_documents": False}, ["get_current_time"]),
    ],
    ids=["assistant", "agent-with-documents", "agent-without-documents"],
)
def test_agent_gets_only_its_tools(
    client: TestClient,
    providers: FakeProviders,
    agent: dict[str, Any] | None,
    tools: list[str],
) -> None:
    client.post("/runs", json={**RUN, "agent": agent})

    sent = providers.last_local_request
    assert [tool["function"]["name"] for tool in sent["tools"]] == tools
    name = agent["name"] if agent else "ultimaGPT"
    assert sent["messages"][0]["content"].startswith(f"You are {name},")


FILE_TOOLS = ["list_files", "read_file", "search_files"]


@pytest.fixture
def workspace_client(client: TestClient, tmp_path: Path) -> TestClient:
    cast("FastAPI", client.app).state.workspace = tmp_path
    return client


def _run_with_files(client: TestClient, files: str, headers: dict[str, str]) -> None:
    agent = {"name": "Юрист", "search_documents": False, "files": files}
    client.post("/runs", json={**RUN, "agent": agent}, headers=headers)


@pytest.mark.parametrize(
    ("files", "tools"),
    [
        ("none", []),
        ("read", FILE_TOOLS),
        ("write", [*FILE_TOOLS, "edit_file", "create_file"]),
    ],
)
def test_agent_of_admin_gets_file_tools_by_its_access(
    workspace_client: TestClient,
    providers: FakeProviders,
    authorize: Authorize,
    files: str,
    tools: list[str],
) -> None:
    headers = authorize(uuid4(), "admin")

    _run_with_files(workspace_client, files, headers)

    sent = providers.last_local_request
    names = [tool["function"]["name"] for tool in sent["tools"]]
    assert names == ["get_current_time", *tools]
    assert ("project" in sent["messages"][0]["content"]) == bool(tools)
    response = workspace_client.get("/workspace", headers=headers)
    assert response.json() == {"status": "ready"}


def test_other_users_do_not_get_project_files(
    workspace_client: TestClient, providers: FakeProviders, authorize: Authorize
) -> None:
    headers = authorize(uuid4())

    _run_with_files(workspace_client, "write", headers)

    assert len(providers.last_local_request["tools"]) == 1
    response = workspace_client.get("/workspace", headers=headers)
    assert response.json() == {"status": "admin_only"}


def test_files_are_off_without_configured_folder(
    client: TestClient, authorize: Authorize
) -> None:
    response = client.get("/workspace", headers=authorize(uuid4(), "admin"))

    assert response.json() == {"status": "off"}


def test_answer_to_unknown_approval_is_rejected(client: TestClient) -> None:
    response = client.post(f"/approvals/{uuid4()}", json={"allowed": True})

    assert response.status_code == 404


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
