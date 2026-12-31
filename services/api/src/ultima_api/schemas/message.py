from datetime import datetime
from typing import Annotated, Any, Self
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from ultima_api.models import MessageRole, MessageStatus
from ultima_api.models.message import FILE_NAME_MAX_LENGTH, MODEL_MAX_LENGTH

MODEL_PATTERN = rf"^[a-z0-9-]{{1,{MODEL_MAX_LENGTH}}}$"
# Без управляющих символов: в имени файла они либо ошибка, либо попытка обмана.
FILE_NAME_PATTERN = r"^[^\x00-\x1f\x7f]+$"
MAX_ATTACHMENTS = 10
# На все файлы сообщения вместе. Больше 1 МиБ не помещается и в большую модель.
MAX_ATTACHMENTS_BYTES = 1024 * 1024


def _check_content(value: str) -> str:
    if not value.strip():
        raise ValueError("content must not be blank")
    if "\0" in value:
        raise ValueError("content must not contain NUL characters")
    return value


class AttachmentCreate(BaseModel):
    name: Annotated[
        str, Field(max_length=FILE_NAME_MAX_LENGTH, pattern=FILE_NAME_PATTERN)
    ]
    content: Annotated[str, AfterValidator(_check_content)]


class MessageCreate(BaseModel):
    # Пробелы по краям сохраняем: в начале может быть отступ кода.
    content: Annotated[str, Field(max_length=100_000), AfterValidator(_check_content)]
    # id из каталога harness. Есть ли там такая модель, проверяет он сам.
    model: Annotated[str, Field(pattern=MODEL_PATTERN)]
    attachments: Annotated[
        list[AttachmentCreate], Field(max_length=MAX_ATTACHMENTS)
    ] = []

    @model_validator(mode="after")
    def check_attachments_size(self) -> Self:
        size = sum(len(file.content.encode()) for file in self.attachments)
        if size > MAX_ATTACHMENTS_BYTES:
            raise ValueError(
                f"Expected attachments up to {MAX_ATTACHMENTS_BYTES} bytes, got {size}"
            )
        return self


class AttachmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    size: int
    deleted: bool


class ToolCallResponse(BaseModel):
    id: str
    name: str
    input: Any
    # null, если ответ прервали раньше, чем инструмент закончил.
    output: str | None
    is_error: bool
    # Изменение, о котором спросили пользователя, в формате unified diff.
    preview: str | None = None


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    position: int
    role: MessageRole
    status: MessageStatus
    content: str
    model: str | None
    attachments: list[AttachmentResponse]
    tool_calls: list[ToolCallResponse]
    stop_reason: str | None
    input_tokens: int | None
    output_tokens: int | None
    cache_read_tokens: int | None
    cache_write_tokens: int | None
    created_at: datetime
