import asyncio
import logging
from collections.abc import AsyncGenerator, Sequence
from contextlib import aclosing

from ultima_harness.agent.events import (
    AgentEvent,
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
    ToolResultsMessage,
    TurnFinished,
    Usage,
)
from ultima_harness.llm.errors import LanguageModelError
from ultima_harness.tools.base import ToolRegistry

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """\
You are ultimaGPT, an assistant for software developers.
Answer in the language of the user's message.
Use tools when they give you facts you do not have; do not guess those facts.
If a request needs a tool you do not have, say so."""


class AgentRunner:
    """Цикл агента: модель отвечает или просит инструменты, и так до ответа."""

    def __init__(self, tools: ToolRegistry, max_turns: int) -> None:
        self._tools = tools
        self._max_turns = max_turns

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
                    system=SYSTEM_PROMPT,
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
            results = await asyncio.gather(*(self._tools.call(call) for call in calls))
            for result in results:
                yield ToolFinished(
                    tool_call_id=result.tool_call_id,
                    output=result.output,
                    is_error=result.is_error,
                )
            messages += [turn.message, ToolResultsMessage(tuple(results))]

        yield _finish("max_turns", usage)


def _finish(stop_reason: str, usage: Usage) -> RunFinished:
    logger.info("Run finished: %s, %s", stop_reason, usage)
    return RunFinished(stop_reason=stop_reason, usage=usage)
