from pydantic import BaseModel


class ApprovalAnswer(BaseModel):
    allowed: bool
