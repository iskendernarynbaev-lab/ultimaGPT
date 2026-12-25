from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from ultima_api.models import MessageRole, MessageStatus
from ultima_api.models.message import MODEL_MAX_LENGTH

MODEL_PATTERN = rf"^[a-z0-9-]{{1,{MODEL_MAX_LENGTH}}}$"


def _check_content(value: str) -> str:
    if not value.strip():
        raise ValueError("content must not be blank")
    if "\0" in value:
        raise ValueError("content must not contain NUL characters")
    return value


class MessageCreate(BaseModel):
    # Пробелы по краям сохраняем: в начале может быть отступ кода.
    content: Annotated[str, Field(max_length=100_000), AfterValidator(_check_content)]
    # id из каталога harness. Есть ли там такая модель, проверяет он сам.
    model: Annotated[str, Field(pattern=MODEL_PATTERN)]


class ToolCallResponse(BaseModel):
    id: str
    name: str
    input: Any
    # null, если ответ прервали раньше, чем инструмент закончил.
    output: str | None
    is_error: bool


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    position: int
    role: MessageRole
    status: MessageStatus
    content: str
    model: str | None
    tool_calls: list[ToolCallResponse]
    stop_reason: str | None
    input_tokens: int | None
    output_tokens: int | None
    cache_read_tokens: int | None
    cache_write_tokens: int | None
    created_at: datetime
