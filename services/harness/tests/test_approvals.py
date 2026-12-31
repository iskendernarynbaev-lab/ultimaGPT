import asyncio
from collections.abc import Awaitable, Callable
from uuid import uuid4

import pytest
from pydantic import BaseModel
from scripted_model import ScriptedModel, call, tool_turn, turn

from ultima_harness.agent import approvals as approvals_module
from ultima_harness.agent.approvals import Approvals
from ultima_harness.agent.events import (
    AgentEvent,
    ApprovalRequested,
    RunFinished,
    ToolFinished,
)
from ultima_harness.agent.runner import AgentRunner
from ultima_harness.exceptions import ApprovalNotFoundError, ToolError
from ultima_harness.llm.base import ToolResultsMessage, UserMessage
from ultima_harness.tools.base import Permission, Tool, ToolRegistry

USER = uuid4()


class NoteInput(BaseModel):
    text: str


class Notes:
    """Инструмент с записью: видно, что и в каком порядке выполнено."""

    def __init__(self) -> None:
        self.saved: list[str] = []

    async def _save(self, tool_input: NoteInput) -> str:
        self.saved.append(tool_input.text)
        return "saved"

    async def _preview(self, tool_input: NoteInput) -> str:
        if tool_input.text == "bad":
            raise ToolError("nothing to change")
        return f"+{tool_input.text}"

    async def _read(self, tool_input: NoteInput) -> str:
        return f"read {tool_input.text}"

    def registry(self) -> ToolRegistry:
        save = Tool(
            name="save",
            description="Save",
            input_model=NoteInput,
            handler=self._save,
            needs=frozenset({Permission.WRITE_FILES}),
            preview=self._preview,
        )
        read = Tool(
            name="read",
            description="Read",
            input_model=NoteInput,
            handler=self._read,
            needs=frozenset({Permission.READ_FILES}),
        )
        return ToolRegistry([save, read])


type Answer = Callable[[Approvals, ApprovalRequested], Awaitable[None]]


async def _allow(approvals: Approvals, request: ApprovalRequested) -> None:
    approvals.answer(USER, request.approval_id, allowed=True)


async def _decline(approvals: Approvals, request: ApprovalRequested) -> None:
    approvals.answer(USER, request.approval_id, allowed=False)


async def _ignore(approvals: Approvals, request: ApprovalRequested) -> None:
    pass


def _run(notes: Notes, model: ScriptedModel, answer: Answer) -> list[AgentEvent]:
    async def collect() -> list[AgentEvent]:
        approvals = Approvals()
        runner = AgentRunner(notes.registry(), 5, "Ты помощник", approvals, USER)
        events: list[AgentEvent] = []
        async for event in runner.run(model, [UserMessage("Привет")]):
            events.append(event)
            if isinstance(event, ApprovalRequested):
                # Пока человек не ответил, ничего не изменено.
                assert event.preview.removeprefix("+") not in notes.saved
                await answer(approvals, event)
        return events

    return asyncio.run(collect())


def _results(model: ScriptedModel) -> ToolResultsMessage:
    results = model.requests[1][-1]
    assert isinstance(results, ToolResultsMessage)
    return results


def test_change_is_made_after_user_allows_it() -> None:
    notes = Notes()
    model = ScriptedModel(tool_turn(call("1", "save", text="a")), turn("Готово"))

    events = _run(notes, model, _allow)

    request = next(event for event in events if isinstance(event, ApprovalRequested))
    assert (request.tool_call_id, request.preview) == ("1", "+a")
    assert notes.saved == ["a"]


def test_declined_change_is_not_made_and_model_knows_it() -> None:
    notes = Notes()
    model = ScriptedModel(tool_turn(call("1", "save", text="a")), turn("Хорошо"))

    events = _run(notes, model, _decline)

    assert notes.saved == []
    result = _results(model).results[0]
    assert result.is_error
    assert "declined" in result.output
    assert isinstance(events[-1], RunFinished)


def test_silence_means_no(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(approvals_module, "APPROVAL_TIMEOUT_SECONDS", 0.01)
    notes = Notes()
    model = ScriptedModel(tool_turn(call("1", "save", text="a")), turn("Хорошо"))

    _run(notes, model, _ignore)

    assert notes.saved == []
    assert "did not answer" in _results(model).results[0].output


def test_each_change_is_asked_about_separately() -> None:
    notes = Notes()
    calls = [call(text, "save", text=text) for text in ("a", "b")]
    model = ScriptedModel(tool_turn(*calls), turn("Готово"))

    async def allow_second(approvals: Approvals, request: ApprovalRequested) -> None:
        approvals.answer(USER, request.approval_id, allowed=request.tool_call_id == "b")

    _run(notes, model, allow_second)

    assert notes.saved == ["b"]


def test_reading_does_not_wait_for_approval_of_a_change() -> None:
    model = ScriptedModel(
        tool_turn(call("1", "save", text="a"), call("2", "read", text="b")),
        turn("Готово"),
    )

    events = _run(Notes(), model, _allow)

    order = [
        event.tool_call_id
        for event in events
        if isinstance(event, ToolFinished | ApprovalRequested)
    ]
    assert order == ["2", "1", "1"]
    # Модель получает результаты в том порядке, в каком просила.
    assert [item.tool_call_id for item in _results(model).results] == ["1", "2"]


def test_impossible_change_is_not_shown_to_user() -> None:
    model = ScriptedModel(tool_turn(call("1", "save", text="bad")), turn("Хорошо"))

    events = _run(Notes(), model, _allow)

    assert not any(isinstance(event, ApprovalRequested) for event in events)
    assert _results(model).results[0].output == "nothing to change"


def test_other_user_can_not_answer() -> None:
    approvals = Approvals()

    with (
        approvals.open(USER) as approval,
        pytest.raises(ApprovalNotFoundError),
    ):
        approvals.answer(uuid4(), approval.id, allowed=True)


def test_second_answer_is_rejected() -> None:
    async def scenario() -> None:
        approvals = Approvals()
        with approvals.open(USER) as approval:
            approvals.answer(USER, approval.id, allowed=False)
            with pytest.raises(ApprovalNotFoundError):
                approvals.answer(USER, approval.id, allowed=True)
            assert await approval.wait() is False

    asyncio.run(scenario())


def test_changing_tool_can_not_be_created_without_preview() -> None:
    async def handler(_: NoteInput) -> str:
        return ""

    with pytest.raises(ValueError, match="preview"):
        Tool(
            name="save",
            description="Save",
            input_model=NoteInput,
            handler=handler,
            needs=frozenset({Permission.WRITE_FILES}),
        )
