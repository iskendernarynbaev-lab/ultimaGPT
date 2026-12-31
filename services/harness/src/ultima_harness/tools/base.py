import asyncio
import logging
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ValidationError

from ultima_harness.exceptions import ToolError
from ultima_harness.llm.base import ToolCall, ToolDefinition, ToolResult

logger = logging.getLogger(__name__)

TOOL_TIMEOUT_SECONDS = 30


class Permission(StrEnum):
    READ_FILES = "read_files"
    WRITE_FILES = "write_files"


# Решает код, а не модель и не текст в промпте.
ASK_USER: frozenset[Permission] = frozenset({Permission.WRITE_FILES})


@dataclass(frozen=True, slots=True)
class Tool[InputT: BaseModel]:
    """Инструмент модели. Схема входа и его проверка берутся из input_model."""

    name: str
    description: str
    input_model: type[InputT]
    handler: Callable[[InputT], Awaitable[str]]
    # Без значения по умолчанию: о правах нового инструмента нельзя забыть.
    needs: frozenset[Permission]
    # Что увидит пользователь перед согласием. Сам ничего не меняет.
    preview: Callable[[InputT], Awaitable[str]] | None = None

    def __post_init__(self) -> None:
        if self.asks_user and self.preview is None:
            raise ValueError(f"Tool {self.name} changes something, expected preview")

    @property
    def asks_user(self) -> bool:
        return bool(self.needs & ASK_USER)

    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name=self.name,
            description=self.description,
            input_schema=self.input_model.model_json_schema(),
        )

    async def call(self, raw_input: object) -> str:
        return await self.handler(self.input_model.model_validate(raw_input))

    async def describe(self, raw_input: object) -> str:
        if self.preview is None:
            raise RuntimeError(f"Tool {self.name} has no preview")
        return await self.preview(self.input_model.model_validate(raw_input))


type _Action = Callable[[Tool[Any], object], Awaitable[str]]


class ToolRegistry:
    """Набор инструментов. Любая ошибка вызова становится ответом для модели."""

    def __init__(self, tools: Iterable[Tool[Any]]) -> None:
        self._tools = {tool.name: tool for tool in tools}

    def definitions(self) -> list[ToolDefinition]:
        return [tool.definition() for tool in self._tools.values()]

    def asks_user(self, call: ToolCall) -> bool:
        tool = self._tools.get(call.name)
        return tool is not None and tool.asks_user

    async def preview(self, call: ToolCall) -> str | ToolResult:
        """Описание изменения или ошибка: тогда спрашивать пользователя не о чем."""
        result = await self._attempt(call, Tool[Any].describe)
        return result if result.is_error else result.output

    async def call(self, call: ToolCall) -> ToolResult:
        return await self._attempt(call, Tool[Any].call)

    async def _attempt(self, call: ToolCall, action: _Action) -> ToolResult:
        try:
            return ToolResult(call.id, await self._run(call, action))
        except ToolError as error:
            return ToolResult(call.id, str(error), is_error=True)
        except Exception:
            # Граница с чужим кодом: сбой инструмента не должен обрывать запуск.
            logger.exception("Tool %s failed", call.name)
            message = "Tool failed with an internal error"
            return ToolResult(call.id, message, is_error=True)

    async def _run(self, call: ToolCall, action: _Action) -> str:
        tool = self._tools.get(call.name)
        if tool is None:
            raise ToolError(f"Unknown tool: {call.name}")
        try:
            async with asyncio.timeout(TOOL_TIMEOUT_SECONDS):
                return await action(tool, call.input)
        except ValidationError as error:
            details = error.json(include_url=False, include_context=False)
            raise ToolError(f"Invalid input: {details}") from error
        except TimeoutError as error:
            raise ToolError(
                f"Tool timed out after {TOOL_TIMEOUT_SECONDS} seconds"
            ) from error
