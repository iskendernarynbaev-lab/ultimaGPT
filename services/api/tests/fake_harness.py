"""Подделка сервиса harness: настоящий HTTP-клиент разбирает настоящий поток."""

import json
from typing import Any

import httpx2

from ultima_api.harness.client import HarnessClient

type Event = dict[str, Any]

USAGE = {
    "input_tokens": 10,
    "output_tokens": 5,
    "cache_read_tokens": 3,
    "cache_write_tokens": 0,
}


def text(value: str) -> Event:
    return {"type": "text_delta", "text": value}


def tool_started(call_id: str = "call_1") -> Event:
    return {
        "type": "tool_started",
        "tool_call_id": call_id,
        "name": "clock",
        "input": {"timezone": "UTC"},
    }


def tool_finished(call_id: str = "call_1", output: str = "12:00") -> Event:
    return {
        "type": "tool_finished",
        "tool_call_id": call_id,
        "output": output,
        "is_error": False,
    }


def finished(stop_reason: str = "end_turn") -> Event:
    return {"type": "run_finished", "stop_reason": stop_reason, "usage": USAGE}


class FakeHarness:
    """Отдаёт заготовленные ответы по очереди и запоминает запросы."""

    def __init__(self) -> None:
        self.responses: list[httpx2.Response | Exception] = []
        self.requests: list[httpx2.Request] = []

    def will_stream(self, *events: Event) -> None:
        body = "".join(
            f": ping\n\nevent: {event['type']}\n"
            f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
            for event in events
        )
        self.will_respond(
            httpx2.Response(
                200, headers={"content-type": "text/event-stream"}, text=body
            )
        )

    def will_respond(self, response: httpx2.Response | Exception) -> None:
        self.responses.append(response)

    def sent_history(self, index: int = -1) -> list[tuple[str, str]]:
        body = json.loads(self.requests[index].content)
        return [(item["role"], item["content"]) for item in body["messages"]]

    def client(self) -> HarnessClient:
        transport = httpx2.MockTransport(self._handle)
        return HarnessClient(
            httpx2.AsyncClient(transport=transport, base_url="http://harness")
        )

    def _handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response
