"""События сервиса harness. Копия его контракта: код друг друга сервисы не импортируют."""

from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, TypeAdapter


class Usage(BaseModel):
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int


class TextDelta(BaseModel):
    type: Literal["text_delta"] = "text_delta"
    text: str


class ToolStarted(BaseModel):
    type: Literal["tool_started"] = "tool_started"
    tool_call_id: str
    name: str
    input: Any


class ApprovalRequested(BaseModel):
    """Инструмент ждёт решения. Ответ браузер отправляет сразу в harness."""

    type: Literal["approval_requested"] = "approval_requested"
    approval_id: UUID
    tool_call_id: str
    preview: str


class ToolFinished(BaseModel):
    type: Literal["tool_finished"] = "tool_finished"
    tool_call_id: str
    output: str
    is_error: bool


class RunFinished(BaseModel):
    type: Literal["run_finished"] = "run_finished"
    stop_reason: str
    usage: Usage


class RunFailed(BaseModel):
    """По code интерфейс выбирает, что показать пользователю."""

    type: Literal["run_failed"] = "run_failed"
    code: str
    message: str


type HarnessEvent = Annotated[
    TextDelta
    | ToolStarted
    | ApprovalRequested
    | ToolFinished
    | RunFinished
    | RunFailed,
    Field(discriminator="type"),
]

harness_event_adapter: TypeAdapter[HarnessEvent] = TypeAdapter(HarnessEvent)
