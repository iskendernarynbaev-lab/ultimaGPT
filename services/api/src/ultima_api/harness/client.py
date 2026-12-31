from collections.abc import AsyncGenerator, Sequence
from typing import Literal, NotRequired, TypedDict

import httpx2
from pydantic import BaseModel, ValidationError

from ultima_api.harness.events import (
    HarnessEvent,
    RunFailed,
    RunFinished,
    harness_event_adapter,
)

# Пока модель думает, harness шлёт пинги каждые 15 секунд. Минута тишины – он завис.
TIMEOUT = httpx2.Timeout(5, read=60)


class HistoryFile(TypedDict):
    name: str
    content: str


class HistoryMessage(TypedDict):
    role: Literal["user", "assistant"]
    content: str
    attachments: NotRequired[list[HistoryFile]]


class AgentProfile(TypedDict):
    """Чем этот агент отличается от обычного помощника."""

    name: str
    instructions: str
    search_documents: bool
    files: str


class _Refusal(BaseModel):
    """Ошибка, причину которой пользователь может исправить: например, нет ключа."""

    code: str
    detail: str


class HarnessError(Exception):
    """Harness недоступен или нарушил контракт. Причина для логов, не для клиента."""


def create_harness_http_client(base_url: str) -> httpx2.AsyncClient:
    # trust_env=False: токен пользователя не должен уйти через прокси из окружения.
    return httpx2.AsyncClient(base_url=base_url, timeout=TIMEOUT, trust_env=False)


class HarnessClient:
    def __init__(self, http: httpx2.AsyncClient) -> None:
        self._http = http

    async def run(
        self,
        model: str,
        history: Sequence[HistoryMessage],
        access_token: str,
        agent: AgentProfile | None = None,
    ) -> AsyncGenerator[HarnessEvent]:
        """Запустить агента. Последнее событие всегда RunFinished или RunFailed."""
        try:
            async with self._http.sse(
                "/runs",
                method="POST",
                json={"model": model, "messages": history, "agent": agent},
                headers={"Authorization": f"Bearer {access_token}"},
            ) as source:
                if not source.response.is_success:
                    yield await _to_failure(source.response)
                    return
                async for item in source:
                    event = harness_event_adapter.validate_json(item.data)
                    yield event
                    if isinstance(event, RunFinished | RunFailed):
                        return
        except httpx2.HTTPError as error:
            raise HarnessError(f"Request failed: {error!r}") from error
        except ValidationError as error:
            # Без from: в тексте ValidationError есть содержимое переписки.
            raise HarnessError(
                f"Unexpected event: {error.errors(include_input=False)}"
            ) from None
        raise HarnessError("Stream ended without run_finished or run_failed")


async def _to_failure(response: httpx2.Response) -> RunFailed:
    try:
        refusal = _Refusal.model_validate_json(await response.aread())
    except ValidationError:
        raise HarnessError(f"Expected status 200, got {response.status_code}") from None
    return RunFailed(code=refusal.code, message=refusal.detail)
