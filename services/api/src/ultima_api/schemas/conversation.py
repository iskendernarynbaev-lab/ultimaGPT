from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

from ultima_api.models.conversation import TITLE_MAX_LENGTH

Title = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=TITLE_MAX_LENGTH),
]


class ConversationCreate(BaseModel):
    title: Title
    # Кто отвечает в диалоге. Без агента – обычный помощник.
    agent_id: UUID | None = None


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    agent_id: UUID | None
    created_at: datetime


class ConversationListItem(ConversationResponse):
    file_count: int
