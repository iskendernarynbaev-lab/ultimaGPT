from typing import Literal

from pydantic import BaseModel, Field

from ultima_auth.schemas.user import Email, ExistingPassword


class LoginRequest(BaseModel):
    email: Email
    password: ExistingPassword


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 - тип токена, не секрет
    expires_in: int = Field(description="Срок жизни access-токена в секундах")
