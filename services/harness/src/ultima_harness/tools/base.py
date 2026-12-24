import asyncio
import logging
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError

from ultima_harness.exceptions import ToolError
from ultima_harness.llm.base import ToolCall, ToolDefinition, ToolResult

logger = logging.getLogger(__name__)

TOOL_TIMEOUT_SECONDS = 30


@dataclass(frozen=True, slots=True)
class Tool[InputT: BaseModel]:
    """Инструмент модели. Схема входа и его проверка берутся из input_model."""

    name: str
    description: str
    input_model: type[InputT]
    handler: Callable[[InputT], Awaitable[str]]

    def definition(self) -> ToolDefinition:
        return ToolDefinition(
            name=self.name,
            description=self.description,
            input_schema=self.input_model.model_json_schema(),
        )

    async def call(self, raw_input: object) -> str:
        return await self.handler(self.input_model.model_validate(raw_input))


class ToolRegistry:
    """Набор инструментов. Любая ошибка вызова становится ответом для модели."""

    def __init__(self, tools: Iterable[Tool[Any]]) -> None:
        self._tools = {tool.name: tool for tool in tools}

    def definitions(self) -> list[ToolDefinition]:
        return [tool.definition() for tool in self._tools.values()]

    async def call(self, call: ToolCall) -> ToolResult:
        try:
            return ToolResult(call.id, await self._run(call))
        except ToolError as error:
            return ToolResult(call.id, str(error), is_error=True)
        except Exception:
            # Граница с чужим кодом: сбой инструмента не должен обрывать запуск.
            logger.exception("Tool %s failed", call.name)
            message = "Tool failed with an internal error"
            return ToolResult(call.id, message, is_error=True)

    async def _run(self, call: ToolCall) -> str:
        tool = self._tools.get(call.name)
        if tool is None:
            raise ToolError(f"Unknown tool: {call.name}")
        try:
            async with asyncio.timeout(TOOL_TIMEOUT_SECONDS):
                return await tool.call(call.input)
        except ValidationError as error:
            details = error.json(include_url=False, include_context=False)
            raise ToolError(f"Invalid input: {details}") from error
        except TimeoutError as error:
            raise ToolError(
                f"Tool timed out after {TOOL_TIMEOUT_SECONDS} seconds"
            ) from error
