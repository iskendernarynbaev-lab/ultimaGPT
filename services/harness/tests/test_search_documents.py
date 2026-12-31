import asyncio
import json
from collections.abc import Callable

import httpx
import pytest

from ultima_harness.llm.base import ToolCall, ToolResult
from ultima_harness.rag import RagClient
from ultima_harness.tools.base import ToolRegistry
from ultima_harness.tools.search_documents import create_search_documents

type Handler = Callable[[httpx.Request], httpx.Response]

CHUNK = {
    "title": "Отпуска",
    "url": "https://team.atlassian.net/wiki/10",
    "space": "HR",
    "context": "Отпуска > Срок",
    "content": "28 дней",
}


def _search(handler: Handler) -> ToolResult:
    async def run() -> ToolResult:
        transport = httpx.MockTransport(handler)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://rag"
        ) as http:
            tool = create_search_documents(RagClient(http), "user-token")
            call = ToolCall("1", "search_documents", {"query": "отпуск"})
            return await ToolRegistry([tool]).call(call)

    return asyncio.run(run())


def test_documents_are_searched_on_behalf_of_the_user() -> None:
    requests: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"documents": 1, "chunks": [CHUNK]})

    result = _search(handle)

    assert json.loads(result.output) == {"results": [CHUNK]}
    assert requests[0].headers["Authorization"] == "Bearer user-token"
    assert json.loads(requests[0].content) == {"query": "отпуск"}


def test_model_learns_that_nothing_is_connected() -> None:
    def handle(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"documents": 0, "chunks": []})

    assert "Settings" in json.loads(_search(handle).output)["note"]


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500),
        httpx.Response(200, json={"unexpected": "secret page"}),
        httpx.ConnectError("down"),
    ],
)
def test_failed_search_is_an_understandable_error(
    response: httpx.Response | httpx.ConnectError,
) -> None:
    def handle(_: httpx.Request) -> httpx.Response:
        if isinstance(response, httpx.ConnectError):
            raise response
        return response

    result = _search(handle)

    assert result.is_error
    assert result.output.startswith("Document search is unavailable")
