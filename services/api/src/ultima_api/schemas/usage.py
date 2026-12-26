from pydantic import BaseModel, ConfigDict


class UsageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    conversations: int
    files: int
    # В байтах.
    files_size: int
