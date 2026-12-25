from pydantic import BaseModel


class ErrorResponse(BaseModel):
    detail: str


class GoogleLinkRequiredResponse(ErrorResponse):
    link_token: str
