import asyncio
import logging
from collections.abc import AsyncGenerator, Sequence
from contextlib import aclosing
from uuid import UUID

from ultima_harness.agent.approvals import Approvals
from ultima_harness.agent.events import (
    AgentEvent,
    ApprovalRequested,
    RunFailed,
    RunFinished,
    TextDelta,
    ToolFinished,
    ToolStarted,
)
from ultima_harness.llm.base import (
    LanguageModel,
    Message,
    StopReason,
    TextChunk,
    ToolCall,
    ToolResult,
    ToolResultsMessage,
    TurnFinished,
    Usage,
)
from ultima_harness.llm.errors import LanguageModelError
from ultima_harness.tools.base import ToolRegistry

logger = logging.getLogger(__name__)

DECLINED = (
    "The user declined this change, nothing is changed. Do not repeat it: "
    "explain in your answer what you wanted to do, or ask what they prefer"
)
NO_ANSWER = "The user did not answer in time, nothing is changed. Finish your answer"


class AgentRunner:
    """Цикл агента: модель отвечает или просит инструменты, и так до ответа."""

    def __init__(
        self,
        tools: ToolRegistry,
        max_turns: int,
        system_prompt: str,
        approvals: Approvals,
        user_id: UUID,
    ) -> None:
        self._tools = tools
        self._max_turns = max_turns
        self._system_prompt = system_prompt
        self._approvals = approvals
        self._user_id = user_id

    async def run(
        self, model: LanguageModel, history: Sequence[Message]
    ) -> AsyncGenerator[AgentEvent]:
        """Выполнить запуск. Последнее событие всегда RunFinished или RunFailed.

        Ошибки приходят событием, а не исключением: к этому моменту клиент
        уже получил код 200 и часть ответа.
        """
        try:
            # aclosing сразу обрывает запрос к модели, если клиент отключился.
            async with aclosing(self._loop(model, history)) as events:
                async for event in events:
                    yield event
        except LanguageModelError as error:
            logger.exception("Model request failed")
            yield RunFailed(code=error.code, message=str(error))
        except Exception:
            logger.exception("Run failed")
            yield RunFailed(code="internal", message="Internal error, see harness logs")

    async def _loop(
        self, model: LanguageModel, history: Sequence[Message]
    ) -> AsyncGenerator[AgentEvent]:
        messages = [*history]
        usage = Usage()
        for _ in range(self._max_turns):
            turn: TurnFinished | None = None
            async with aclosing(
                model.stream(
                    system=self._system_prompt,
                    messages=messages,
                    tools=self._tools.definitions(),
                )
            ) as stream:
                async for event in stream:
                    match event:
                        case TextChunk(text=text):
                            yield TextDelta(text=text)
                        case TurnFinished():
                            turn = event
            if turn is None:
                raise RuntimeError("Expected TurnFinished as the last model event")

            usage += turn.usage
            # При любой другой причине вызов мог оборваться: выполнять его нельзя.
            if turn.stop_reason is not StopReason.TOOL_USE:
                yield _finish(turn.stop_reason, usage)
                return

            calls = turn.message.tool_calls
            for call in calls:
                yield ToolStarted(
                    tool_call_id=call.id, name=call.name, input=call.input
                )
            results: dict[int, ToolResult] = {}
            async with aclosing(self._execute(calls, results)) as events:
                async for event in events:
                    yield event
            # По номеру, а не по id: некоторые серверы повторяют id.
            ordered = tuple(results[index] for index in range(len(calls)))
            messages += [turn.message, ToolResultsMessage(ordered)]

        yield _finish("max_turns", usage)

    async def _execute(
        self, calls: Sequence[ToolCall], results: dict[int, ToolResult]
    ) -> AsyncGenerator[AgentEvent]:
        """Выполнить вызовы одного хода и записать результаты под их номерами.

        Чтение идёт сразу и параллельно. Изменения – по одному: следующее может
        зависеть от предыдущего, и человек решает о каждом отдельно.
        """
        asking = [i for i, call in enumerate(calls) if self._tools.asks_user(call)]
        free = [i for i in range(len(calls)) if i not in asking]
        done = await asyncio.gather(*(self._tools.call(calls[i]) for i in free))
        for index, result in zip(free, done, strict=True):
            results[index] = result
            yield _to_event(result)

        for index in asking:
            call = calls[index]
            preview = await self._tools.preview(call)
            if isinstance(preview, ToolResult):
                result = preview
            else:
                with self._approvals.open(self._user_id) as approval:
                    yield ApprovalRequested(
                        approval_id=approval.id, tool_call_id=call.id, preview=preview
                    )
                    allowed = await approval.wait()
                if allowed:
                    result = await self._tools.call(call)
                else:
                    reason = NO_ANSWER if allowed is None else DECLINED
                    result = ToolResult(call.id, reason, is_error=True)
            results[index] = result
            yield _to_event(result)


def _to_event(result: ToolResult) -> ToolFinished:
    return ToolFinished(
        tool_call_id=result.tool_call_id,
        output=result.output,
        is_error=result.is_error,
    )


def _finish(stop_reason: str, usage: Usage) -> RunFinished:
    logger.info("Run finished: %s, %s", stop_reason, usage)
    return RunFinished(stop_reason=stop_reason, usage=usage)
