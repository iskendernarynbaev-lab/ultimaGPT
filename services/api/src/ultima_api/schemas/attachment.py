from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class StoredFileResponse(BaseModel):
    """Файл в общем списке, вместе с диалогом, где его приложили."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    size: int
    created_at: datetime
    conversation_id: UUID
    conversation_title: str
