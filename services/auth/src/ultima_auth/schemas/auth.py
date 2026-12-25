from typing import Literal

from pydantic import BaseModel, Field

from ultima_auth.schemas.user import Email, ExistingPassword


class LoginRequest(BaseModel):
    email: Email
    password: ExistingPassword


class GoogleConfigResponse(BaseModel):
    client_id: str | None = Field(description="null, если вход через Google выключен")


class GoogleLoginRequest(BaseModel):
    code: str = Field(min_length=1, max_length=2048)
    code_verifier: str = Field(min_length=43, max_length=128)
    redirect_uri: str = Field(min_length=1, max_length=2048)


class GoogleLinkRequest(BaseModel):
    link_token: str = Field(max_length=4096)
    password: ExistingPassword


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105 - тип токена, не секрет
    expires_in: int = Field(description="Срок жизни access-токена в секундах")
