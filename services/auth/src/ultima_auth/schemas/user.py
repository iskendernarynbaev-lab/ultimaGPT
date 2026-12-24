from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
)

from ultima_auth.models import Role

type Email = Annotated[EmailStr, AfterValidator(str.lower)]
type NewPassword = Annotated[SecretStr, Field(min_length=12, max_length=128)]
# Без минимума: старый пароль проверяем как есть, даже если правила изменились.
type ExistingPassword = Annotated[SecretStr, Field(max_length=128)]


class RegisterRequest(BaseModel):
    email: Email
    password: NewPassword


class UserCreate(RegisterRequest):
    role: Role = Role.USER


class UserUpdate(BaseModel):
    email: Email | None = None
    password: NewPassword | None = None
    role: Role | None = None
    is_active: bool | None = None


class ProfileUpdate(BaseModel):
    current_password: ExistingPassword
    email: Email | None = None
    new_password: NewPassword | None = None


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    role: Role
    is_active: bool
    created_at: datetime
    updated_at: datetime


class UserListResponse(BaseModel):
    items: list[UserResponse]
    total: int
