"""События запуска агента: контракт с клиентом, одинаковый для всех моделей."""

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel

from ultima_harness.llm.base import Usage


class TextDelta(BaseModel):
    type: Literal["text_delta"] = "text_delta"
    text: str


class ToolStarted(BaseModel):
    type: Literal["tool_started"] = "tool_started"
    tool_call_id: str
    name: str
    input: Any


class ApprovalRequested(BaseModel):
    """Инструмент ждёт решения пользователя: POST /approvals/{approval_id}."""

    type: Literal["approval_requested"] = "approval_requested"
    approval_id: UUID
    tool_call_id: str
    # Что именно изменится, в формате unified diff.
    preview: str


class ToolFinished(BaseModel):
    type: Literal["tool_finished"] = "tool_finished"
    tool_call_id: str
    output: str
    is_error: bool


class RunFinished(BaseModel):
    """stop_reason: end_turn, max_tokens, refusal, other или max_turns."""

    type: Literal["run_finished"] = "run_finished"
    stop_reason: str
    usage: Usage


class RunFailed(BaseModel):
    """code: код из llm/errors.py или internal."""

    type: Literal["run_failed"] = "run_failed"
    code: str
    message: str


type AgentEvent = (
    TextDelta | ToolStarted | ApprovalRequested | ToolFinished | RunFinished | RunFailed
)
