import asyncio
from typing import Any
from uuid import uuid4

import pytest
from pydantic import BaseModel
from scripted_model import ScriptedModel, call, tool_turn, turn

from ultima_harness.agent.approvals import Approvals
from ultima_harness.agent.events import (
    AgentEvent,
    RunFailed,
    RunFinished,
    TextDelta,
    ToolFinished,
    ToolStarted,
)
from ultima_harness.agent.runner import AgentRunner
from ultima_harness.exceptions import ToolError
from ultima_harness.llm.base import (
    StopReason,
    ToolCall,
    ToolResult,
    ToolResultsMessage,
    Usage,
    UserMessage,
)
from ultima_harness.llm.errors import ModelRateLimitError
from ultima_harness.tools.base import Tool, ToolRegistry


class EchoInput(BaseModel):
    value: str


async def _echo(tool_input: EchoInput) -> str:
    if tool_input.value == "expected":
        raise ToolError("expected problem")
    if tool_input.value == "crash":
        raise RuntimeError("secret detail")
    return tool_input.value


ECHO = Tool(
    name="echo",
    description="Echo",
    input_model=EchoInput,
    handler=_echo,
    needs=frozenset(),
)


def _run(model: ScriptedModel, max_turns: int = 5) -> list[AgentEvent]:
    async def collect() -> list[AgentEvent]:
        tools = ToolRegistry([ECHO])
        runner = AgentRunner(tools, max_turns, "Ты помощник", Approvals(), uuid4())
        return [event async for event in runner.run(model, [UserMessage("Привет")])]

    return asyncio.run(collect())


def test_text_answer_is_streamed_and_finished() -> None:
    events = _run(ScriptedModel(turn("Здравствуй")))

    assert events == [
        TextDelta(text="Здравствуй"),
        RunFinished(
            stop_reason="end_turn", usage=Usage(input_tokens=10, output_tokens=5)
        ),
    ]


def test_model_gets_the_system_prompt_of_the_run() -> None:
    model = ScriptedModel(turn("Здравствуй"))

    _run(model)

    assert model.systems == ["Ты помощник"]


def test_tool_results_are_returned_to_model_together() -> None:
    first = tool_turn(
        call("call_1", "echo", value="a"), call("call_2", "echo", value="b")
    )
    model = ScriptedModel(first, turn("Готово"))

    events = _run(model)

    assert [type(event) for event in events] == [
        ToolStarted,
        ToolStarted,
        ToolFinished,
        ToolFinished,
        TextDelta,
        RunFinished,
    ]
    assert model.requests[1] == [
        UserMessage("Привет"),
        first.message,
        ToolResultsMessage((ToolResult("call_1", "a"), ToolResult("call_2", "b"))),
    ]


@pytest.mark.parametrize(
    ("name", "tool_input", "message"),
    [
        ("echo", {"value": "expected"}, "expected problem"),
        ("echo", {"value": "crash"}, "internal error"),
        ("echo", {}, "Invalid input"),
        ("echo", '{"value": ', "Invalid input"),
        ("missing", {}, "Unknown tool"),
    ],
)
def test_tool_failure_is_reported_to_model(
    name: str, tool_input: Any, message: str
) -> None:
    model = ScriptedModel(
        tool_turn(ToolCall("call_1", name, tool_input)), turn("Не вышло")
    )

    events = _run(model)

    results = model.requests[1][-1]
    assert isinstance(results, ToolResultsMessage)
    assert results.results[0].is_error
    assert message in results.results[0].output
    assert "secret detail" not in results.results[0].output
    assert isinstance(events[-1], RunFinished)


def test_run_stops_after_max_turns() -> None:
    again = tool_turn(call("call_1", "echo", value="again"))
    model = ScriptedModel(again, again, again)

    finished = _run(model, max_turns=3)[-1]

    assert finished == RunFinished(
        stop_reason="max_turns", usage=Usage(input_tokens=30, output_tokens=15)
    )


@pytest.mark.parametrize("stop_reason", [StopReason.MAX_TOKENS, StopReason.REFUSAL])
def test_tools_of_interrupted_turn_are_not_run(stop_reason: StopReason) -> None:
    partial = call("call_1", "echo", value="partial")

    events = _run(ScriptedModel(turn("", partial, stop_reason=stop_reason)))

    assert [type(event) for event in events] == [RunFinished]


def test_model_error_becomes_event() -> None:
    events = _run(ScriptedModel(ModelRateLimitError()))

    assert events == [
        RunFailed(code="model_rate_limit", message=str(ModelRateLimitError()))
    ]


def test_unexpected_error_becomes_event_without_details() -> None:
    events = _run(ScriptedModel(RuntimeError("secret detail")))

    assert events == [
        RunFailed(code="internal", message="Internal error, see harness logs")
    ]
